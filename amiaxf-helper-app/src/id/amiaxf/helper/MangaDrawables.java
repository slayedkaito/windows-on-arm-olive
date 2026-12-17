package id.amiaxf.helper;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;

/**
 * Custom Manga-style Android Drawables:
 *  - MangaPaperDrawable: Warm off-white manga paper with subtle screentone halftone dots & top speedlines
 *  - MangaPanelDrawable: Bold black ink comic frame + solid offset comic drop shadow + corner screentone
 *  - MangaSpeechDrawable: Comic speech bubble with crisp ink border and left-pointing tail
 *  - MangaButtonDrawable: Tactile manga action button with solid black offset shadow
 */
public final class MangaDrawables {

    public static final int INK       = 0xFF111111;
    public static final int PAPER     = 0xFFFFFDF7;
    public static final int CARD_BG   = 0xFFFFFFFF;
    public static final int PINK      = 0xFFEC4899;
    public static final int PINK_SOFT = 0xFFFCE7F3;
    public static final int GREEN     = 0xFF10B981;
    public static final int GREEN_SOFT= 0xFFD1FAE5;
    public static final int AMBER     = 0xFFF59E0B;
    public static final int SLATE     = 0xFF475569;

    public static final class MangaPaperDrawable extends Drawable {
        private final float dp;
        private final Paint bgPaint = new Paint();
        private final Paint dotPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint rayPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        public MangaPaperDrawable(float density) {
            this.dp = density;
            bgPaint.setColor(PAPER);
            dotPaint.setColor(0x16111111);
            dotPaint.setStyle(Paint.Style.FILL);
            rayPaint.setColor(0x16EC4899);
            rayPaint.setStrokeWidth(2.2f * dp);
        }

        @Override
        public void draw(Canvas c) {
            Rect b = getBounds();
            c.drawRect(b, bgPaint);

            // Subtle manga screentone halftone dots along right & bottom margins
            float step = 11f * dp;
            float r = 1.4f * dp;
            for (float y = step; y < b.height(); y += step) {
                for (float x = b.width() - 90f * dp; x < b.width(); x += step) {
                    float alpha = (x - (b.width() - 90f * dp)) / (90f * dp);
                    dotPaint.setAlpha((int) (26 * Math.max(0f, alpha)));
                    c.drawCircle(x, y, r, dotPaint);
                }
            }

            // Dramatic manga radial speedlines in top hero region
            float cx = b.width() * 0.22f;
            float cy = 82f * dp;
            for (int deg = 0; deg < 360; deg += 15) {
                double rad = Math.toRadians(deg);
                float r1 = 68f * dp;
                float r2 = 240f * dp;
                float x1 = cx + (float) Math.cos(rad) * r1;
                float y1 = cy + (float) Math.sin(rad) * r1;
                float x2 = cx + (float) Math.cos(rad) * r2;
                float y2 = cy + (float) Math.sin(rad) * r2;
                if (y1 < 220f * dp || y2 < 220f * dp) {
                    c.drawLine(x1, y1, x2, y2, rayPaint);
                }
            }
        }

        @Override public void setAlpha(int a) {}
        @Override public void setColorFilter(ColorFilter cf) {}
        @Override public int getOpacity() { return PixelFormat.OPAQUE; }
    }

    public static final class MangaPanelDrawable extends Drawable {
        private final float dp;
        private final int fillColor;
        private final int accentColor;
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint inkPaint  = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint shadowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint dotPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        public MangaPanelDrawable(float density, int fillColor, int accentColor) {
            this.dp = density;
            this.fillColor = fillColor;
            this.accentColor = accentColor;
            fillPaint.setColor(fillColor);
            fillPaint.setStyle(Paint.Style.FILL);
            shadowPaint.setColor(INK);
            shadowPaint.setStyle(Paint.Style.FILL);
            inkPaint.setColor(INK);
            inkPaint.setStyle(Paint.Style.STROKE);
            inkPaint.setStrokeWidth(2.8f * dp);
            dotPaint.setColor(accentColor);
            dotPaint.setAlpha(45);
            dotPaint.setStyle(Paint.Style.FILL);
        }

        @Override
        public void draw(Canvas c) {
            Rect b = getBounds();
            float sh = 5f * dp;
            float st = 1.5f * dp;
            float rad = 6f * dp;

            RectF shadowRect = new RectF(b.left + sh, b.top + sh, b.right, b.bottom);
            c.drawRoundRect(shadowRect, rad, rad, shadowPaint);

            RectF cardRect = new RectF(b.left + st, b.top + st, b.right - sh, b.bottom - sh);
            c.drawRoundRect(cardRect, rad, rad, fillPaint);

            // Manga halftone corner accent (top-right inside panel)
            float step = 7f * dp;
            for (int row = 0; row < 4; row++) {
                for (int col = 0; col < 5 - row; col++) {
                    float cx = cardRect.right - (10f * dp) - col * step;
                    float cy = cardRect.top + (10f * dp) + row * step;
                    c.drawCircle(cx, cy, 1.6f * dp, dotPaint);
                }
            }

            // Top accent ink bar
            Paint bar = new Paint(Paint.ANTI_ALIAS_FLAG);
            bar.setColor(accentColor);
            c.drawRect(cardRect.left + st, cardRect.top + st, cardRect.right - st, cardRect.top + 5f * dp, bar);

            c.drawRoundRect(cardRect, rad, rad, inkPaint);
        }

        @Override public void setAlpha(int a) {}
        @Override public void setColorFilter(ColorFilter cf) {}
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    public static final class MangaSpeechDrawable extends Drawable {
        private final float dp;
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint shadowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        public MangaSpeechDrawable(float density) {
            this.dp = density;
            fillPaint.setColor(Color.WHITE);
            fillPaint.setStyle(Paint.Style.FILL);
            shadowPaint.setColor(INK);
            shadowPaint.setStyle(Paint.Style.FILL);
            strokePaint.setColor(INK);
            strokePaint.setStyle(Paint.Style.STROKE);
            strokePaint.setStrokeWidth(2.5f * dp);
            strokePaint.setStrokeJoin(Paint.Join.ROUND);
        }

        @Override
        public void draw(Canvas c) {
            Rect b = getBounds();
            float tail = 10f * dp;
            float sh = 3.5f * dp;
            float rad = 10f * dp;

            RectF shBox = new RectF(b.left + tail + sh, b.top + sh, b.right, b.bottom);
            c.drawRoundRect(shBox, rad, rad, shadowPaint);

            RectF box = new RectF(b.left + tail, b.top + 1.5f * dp, b.right - sh, b.bottom - sh);
            c.drawRoundRect(box, rad, rad, fillPaint);
            c.drawRoundRect(box, rad, rad, strokePaint);

            // Speech tail pointing left toward the AmiaXf vector logo
            float midY = box.centerY();
            Path p = new Path();
            p.moveTo(box.left + 2f * dp, midY - 6f * dp);
            p.lineTo(b.left + 1.5f * dp, midY);
            p.lineTo(box.left + 2f * dp, midY + 7f * dp);
            p.close();
            c.drawPath(p, fillPaint);

            Path pStroke = new Path();
            pStroke.moveTo(box.left, midY - 6f * dp);
            pStroke.lineTo(b.left + 1.5f * dp, midY);
            pStroke.lineTo(box.left, midY + 7f * dp);
            c.drawPath(pStroke, strokePaint);
        }

        @Override public void setAlpha(int a) {}
        @Override public void setColorFilter(ColorFilter cf) {}
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    public static final class MangaButtonDrawable extends Drawable {
        private final float dp;
        private final int bgColor;
        private boolean pressed = false;
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint inkPaint  = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint shadowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);

        public MangaButtonDrawable(float density, int bgColor) {
            this.dp = density;
            this.bgColor = bgColor;
            fillPaint.setColor(bgColor);
            fillPaint.setStyle(Paint.Style.FILL);
            shadowPaint.setColor(INK);
            shadowPaint.setStyle(Paint.Style.FILL);
            inkPaint.setColor(INK);
            inkPaint.setStyle(Paint.Style.STROKE);
            inkPaint.setStrokeWidth(2.6f * dp);
        }

        @Override
        protected boolean onStateChange(int[] state) {
            boolean p = false;
            for (int s : state) {
                if (s == android.R.attr.state_pressed) p = true;
            }
            if (p != pressed) {
                pressed = p;
                invalidateSelf();
                return true;
            }
            return false;
        }

        @Override public boolean isStateful() { return true; }

        @Override
        public void draw(Canvas c) {
            Rect b = getBounds();
            float sh = 4.5f * dp;
            float rad = 6f * dp;
            float shift = pressed ? (2.5f * dp) : 0f;

            RectF shadow = new RectF(b.left + sh, b.top + sh, b.right, b.bottom);
            c.drawRoundRect(shadow, rad, rad, shadowPaint);

            RectF body = new RectF(
                b.left + 1.5f * dp + shift,
                b.top + 1.5f * dp + shift,
                b.right - sh + shift,
                b.bottom - sh + shift
            );
            c.drawRoundRect(body, rad, rad, fillPaint);
            c.drawRoundRect(body, rad, rad, inkPaint);
        }

        @Override public void setAlpha(int a) {}
        @Override public void setColorFilter(ColorFilter cf) {}
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }
}
