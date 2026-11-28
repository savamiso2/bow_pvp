package io.github.savamiso2.bowrounds.game;

import io.github.savamiso2.bowrounds.BowRounds;
import io.papermc.paper.datacomponent.DataComponentTypes;
import io.papermc.paper.datacomponent.item.DyedItemColor;
import net.kyori.adventure.key.Key;
import org.bukkit.Bukkit;
import org.bukkit.Color;
import org.bukkit.Location;
import org.bukkit.Material;
import org.bukkit.Sound;
import org.bukkit.block.BlockFace;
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
 */
final class ArrowFx {

    private static final int HIT_FRAMES = 5;
    private static final int IMPACT_FRAMES = 4;
    private static final double SOUND_RANGE = 24;

    private ArrowFx() {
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

    /** 当たった場所にピンクの火花を出す。 */
    static void hit(BowRounds plugin, Location at) {
        animate(plugin, at, "hit_", HIT_FRAMES, 1.1f, null);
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
        animate(plugin, spot, "impact_", IMPACT_FRAMES, 0.7f, color);
        for (Player p : spot.getNearbyPlayers(SOUND_RANGE)) {
            if (CardArt.hasPack(p)) {
                play(p, spot, "fx.impact", 0.6f, 0.9f + (float) Math.random() * 0.2f);
            }
        }
    }

    // ---- 共通 ----

    /** コマ送りのスプライトを1tickごとに差し替えて流し、最後に消す。 */
    private static void animate(BowRounds plugin, Location at, String prefix, int frames, float scale, Color tint) {
        if (Bukkit.getOnlinePlayers().stream().noneMatch(CardArt::hasPack)) {
            return;
        }
        ItemDisplay display = at.getWorld().spawn(at, ItemDisplay.class, d -> {
            d.setPersistent(false);
            d.setVisibleByDefault(false);
            d.setBillboard(Display.Billboard.CENTER);
            d.setBrightness(new Display.Brightness(15, 15));
            d.setItemStack(frame(prefix, 0, tint));
            d.setTransformation(new Transformation(new Vector3f(), new AxisAngle4f(),
                    new Vector3f(scale, scale, scale), new AxisAngle4f()));
        });
        for (Player p : at.getNearbyPlayers(64)) {
            if (CardArt.hasPack(p)) {
                p.showEntity(plugin, display);
            }
        }
        new BukkitRunnable() {
            private int frame = 0;

            @Override
            public void run() {
                frame++;
                if (!display.isValid() || frame >= frames) {
                    display.remove();
                    cancel();
                    return;
                }
                display.setItemStack(frame(prefix, frame, tint));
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
