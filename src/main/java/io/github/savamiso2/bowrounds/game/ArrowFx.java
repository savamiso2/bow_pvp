package io.github.savamiso2.bowrounds.game;

import io.github.savamiso2.bowrounds.BowRounds;
import io.github.savamiso2.bowrounds.card.PlayerStats;
import io.papermc.paper.datacomponent.DataComponentTypes;
import io.papermc.paper.datacomponent.item.DyedItemColor;
import java.util.List;
import java.util.UUID;
import java.util.function.Predicate;
import net.kyori.adventure.key.Key;
import org.bukkit.Color;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.Particle;
import org.bukkit.Sound;
import org.bukkit.block.BlockFace;
import org.bukkit.entity.AbstractArrow;
import org.bukkit.entity.Display;
import org.bukkit.entity.ItemDisplay;
import org.bukkit.entity.Player;
import org.bukkit.inventory.ItemStack;
import org.bukkit.scheduler.BukkitRunnable;
import org.bukkit.util.Transformation;
import org.joml.AxisAngle4f;
import org.joml.Vector3f;

/**
 * 矢の演出セット（リソースパックのドット絵スプライトと効果音）。
 * スプライトはパックを読み込んだ人にだけ見せる（読み込んでいない人には見えない）。
 * 効果音もパックがある人には専用の音、ない人にはバニラの音を鳴らす。
 * 絵と音は resourcepack/generate_fx.py で作っている。
 *
 * <p>見やすさのルール（大人数で撃ち合っても画面がうるさくならないように）:
 * 自分に関係が深いものほど目立たせる。自分の矢の軌跡は控えめ、他人の矢ははっきり。
 * ヒットは当てた本人に大きく、周りには小さく。壁や床への着弾はヒットより小さく暗く。
 * 動きは「当たりの瞬間を長めに見せて、網点で消えていく」。
 */
final class ArrowFx {

    /** コマの並び。最初のコマ（当たりの瞬間）を2tick見せる。 */
    private static final int[] HIT_FRAMES = {0, 0, 1, 2, 3, 4};
    private static final int[] IMPACT_FRAMES = {0, 1, 2, 3};
    private static final double TRAIL_RANGE = 48;
    private static final double SOUND_RANGE = 24;

    private ArrowFx() {
    }

    // ---- 飛んでいる間 ----

    /** 矢の軌跡。毎tick呼ばれる。撃った本人には小さく薄く、ほかの人には撃った人の色ではっきり見せる。 */
    static void trail(AbstractArrow arrow, UUID shooter, PlayerStats stats) {
        Location at = arrow.getLocation();
        Particle.DustOptions own = new Particle.DustOptions(Fx.playerColor(shooter), 0.5f);
        Particle.DustOptions other = new Particle.DustOptions(trailColor(shooter, stats), 1.0f);
        for (Player viewer : at.getNearbyPlayers(TRAIL_RANGE)) {
            boolean mine = viewer.getUniqueId().equals(shooter);
            if (mine && arrow.getTicksLived() % 2 == 1) {
                continue; // 自分の矢は粒を半分にする
            }
            if (!mine && (stats.explosionPower > 0 || stats.homing > 0)) {
                // 危ない矢は形でも分かるようにする
                viewer.spawnParticle(stats.explosionPower > 0 ? Particle.FLAME : Particle.END_ROD, at, 1, 0, 0, 0, 0);
            }
            viewer.spawnParticle(Particle.DUST, at, 1, 0, 0, 0, 0, mine ? own : other);
        }
    }

    private static Color trailColor(UUID shooter, PlayerStats stats) {
        return stats.poisonTicks > 0 ? Color.fromRGB(90, 200, 60) : Fx.playerColor(shooter);
    }

    // ---- 撃ったとき ----

    static void shoot(Player shooter) {
        Location at = shooter.getEyeLocation();
        for (Player p : at.getNearbyPlayers(SOUND_RANGE)) {
            if (CardArt.hasPack(p)) {
                play(p, at, "fx.shoot", p.equals(shooter) ? 0.6f : 0.35f, 0.95f + (float) Math.random() * 0.1f);
            }
        }
    }

    // ---- 相手に当たったとき ----

    /** 当たった場所にイエローの火花を出す。当てた本人には大きく、ほかの人には小さく。 */
    static void hit(BowRounds plugin, Location at, Player shooter) {
        animate(plugin, at, "hit_", HIT_FRAMES, 1.3f, null, p -> p.equals(shooter));
        animate(plugin, at, "hit_", HIT_FRAMES, 0.75f, null, p -> !p.equals(shooter));
    }

    /** 撃った人への命中音。 */
    static void hitSound(Player shooter) {
        if (CardArt.hasPack(shooter)) {
            play(shooter, shooter.getLocation(), "fx.hit", 0.9f, 1f);
        } else {
            shooter.playSound(shooter.getLocation(), Sound.ENTITY_ARROW_HIT_PLAYER, 0.8f, 1.3f);
        }
    }

    // ---- 壁や床に刺さったとき ----

    /** 刺さった面に、撃った人の色の小さな火花を出す。 */
    static void impact(BowRounds plugin, Location at, BlockFace face, Color color) {
        Location spot = at.clone();
        if (face != null) {
            spot.add(face.getDirection().multiply(0.1));
        }
        animate(plugin, spot, "impact_", IMPACT_FRAMES, 0.6f, color, p -> true);
        for (Player p : spot.getNearbyPlayers(SOUND_RANGE)) {
            if (CardArt.hasPack(p)) {
                play(p, spot, "fx.impact", 0.6f, 0.9f + (float) Math.random() * 0.2f);
            }
        }
    }

    // ---- 共通 ----

    /** コマ送りのスプライトを1tickごとに差し替えて流し、最後に消す。 */
    private static void animate(BowRounds plugin, Location at, String prefix, int[] frames, float scale, Color tint,
                                Predicate<Player> viewers) {
        List<Player> shown = at.getNearbyPlayers(64).stream()
                .filter(p -> CardArt.hasPack(p) && viewers.test(p))
                .toList();
        if (shown.isEmpty()) {
            return;
        }
        ItemDisplay display = at.getWorld().spawn(at, ItemDisplay.class, d -> {
            d.setPersistent(false);
            d.setVisibleByDefault(false);
            d.setBillboard(Display.Billboard.CENTER);
            d.setBrightness(new Display.Brightness(15, 15));
            d.setItemStack(frame(prefix, frames[0], tint));
            d.setTransformation(new Transformation(new Vector3f(), new AxisAngle4f(),
                    new Vector3f(scale, scale, scale), new AxisAngle4f()));
        });
        for (Player p : shown) {
            p.showEntity(plugin, display);
        }
        new BukkitRunnable() {
            private int frame = 0;

            @Override
            public void run() {
                frame++;
                if (!display.isValid() || frame >= frames.length) {
                    display.remove();
                    cancel();
                    return;
                }
                if (frames[frame] != frames[frame - 1]) {
                    display.setItemStack(frame(prefix, frames[frame], tint));
                }
            }
        }.runTaskTimer(plugin, 1L, 1L);
    }

    private static ItemStack frame(String prefix, int index, Color tint) {
        ItemStack item = ItemStack.of(Material.PAPER);
        item.setData(DataComponentTypes.ITEM_MODEL, Key.key("bowrounds", "fx/" + prefix + index));
        if (tint != null) {
            item.setData(DataComponentTypes.DYED_COLOR, DyedItemColor.dyedItemColor(tint));
        }
        return item;
    }

    private static void play(Player listener, Location at, String sound, float volume, float pitch) {
        listener.playSound(net.kyori.adventure.sound.Sound.sound(Key.key("bowrounds", sound),
                net.kyori.adventure.sound.Sound.Source.PLAYER, volume, pitch), at.getX(), at.getY(), at.getZ());
    }
}
