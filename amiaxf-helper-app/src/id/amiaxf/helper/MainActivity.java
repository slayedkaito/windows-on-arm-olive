package id.amiaxf.helper;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.StatFs;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {

    private static final String UEFI_ASSET_NAME = "mu-silicium-olive.img";
    private static final String WORK_DIR_NAME   = "AmiaXfHelper";
    private static final String BACKUP_REC_NAME = "orangefox_backup.img";
    private static final String EXTRACTED_UEFI  = "mu-silicium-olive-v316.img";
    private static final String RECOVERY_DEV    = "/dev/block/by-name/recovery";
    private static final String EXPECTED_DEVICE = "olive";
    private static final long   MIN_REC_BYTES   = 64L * 1024L * 1024L;
    private static final String UEFI_HDR_SHA256 = "f483c3eeb26704319b1899b5a5d347a9a02d0cdb221312433b42d7128d835bfb";
    private static final String UEFI_HDR_LEGACY = "8eba356f602c88a1190a5bbcbabae139604879f873ab5fb2f9fe93ef3a1a1e79";
    private static final String UEFI_FULL_SHA256 = "1b709bddf99045b98b9f8ebe027728accdae6405ad25e98be978c7a57fa71d28";
    private static final int    UEFI_EXACT_SIZE = 1257472;

    private float dp;
    private final ExecutorService bg = Executors.newSingleThreadExecutor();

    private TextView tvSpeech;
    private TextView tvRootBadge;
    private TextView tvWinPath;
    private TextView tvStorageText;
    private View     storageBarFill;
    private TextView tvRecoveryStatus;
    private TextView tvActionLog;

    private boolean isRooted = false;
    private boolean uefiInRecovery = false;
    private String  winRootPath = null;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        dp = getResources().getDisplayMetrics().density;
        setContentView(buildMangaUi());
        refreshSystemStatus();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        bg.shutdownNow();
    }

    private int px(float v) { return (int) (v * dp + 0.5f); }

    private View buildMangaUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackground(new MangaDrawables.MangaPaperDrawable(dp));
        scroll.setFillViewport(true);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(px(14), px(16), px(14), px(28));
        scroll.addView(root, new ViewGroup.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // === TOP MANGA HEADER BAR ===
        LinearLayout topStrip = new LinearLayout(this);
        topStrip.setOrientation(LinearLayout.HORIZONTAL);
        topStrip.setGravity(Gravity.CENTER_VERTICAL);
        topStrip.setPadding(px(10), px(6), px(10), px(6));
        GradientDrawable stripBg = new GradientDrawable();
        stripBg.setColor(MangaDrawables.INK);
        stripBg.setCornerRadius(px(4));
        topStrip.setBackground(stripBg);

        TextView tvBanner = new TextView(this);
        tvBanner.setText("アミアXf HELPER ♡ REDMI 8 WOA");
        tvBanner.setTextColor(Color.WHITE);
        tvBanner.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        tvBanner.setTextSize(12f);
        topStrip.addView(tvBanner, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView tvVer = new TextView(this);
        tvVer.setText(" UEFI v3.16 ☆ ");
        tvVer.setTextColor(MangaDrawables.INK);
        tvVer.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        tvVer.setTextSize(10f);
        GradientDrawable verBg = new GradientDrawable();
        verBg.setColor(MangaDrawables.GREEN);
        verBg.setCornerRadius(px(3));
        tvVer.setBackground(verBg);
        topStrip.addView(tvVer);

        root.addView(topStrip, lpMargin(0, 0, 0, 14));

        // === HERO SECTION: VECTOR LOGO (WINDOWS + Xf RIBBON + アミア) + WEEB DEV SPEECH BUBBLE ===
        LinearLayout hero = new LinearLayout(this);
        hero.setOrientation(LinearLayout.HORIZONTAL);
        hero.setGravity(Gravity.CENTER_VERTICAL);

        ImageView ivLogo = new ImageView(this);
        ivLogo.setImageResource(R.drawable.ic_amiaxf_logo);
        LinearLayout.LayoutParams lpLogo = new LinearLayout.LayoutParams(px(96), px(96));
        lpLogo.rightMargin = px(8);
        hero.addView(ivLogo, lpLogo);

        LinearLayout speechWrap = new LinearLayout(this);
        speechWrap.setOrientation(LinearLayout.VERTICAL);
        speechWrap.setBackground(new MangaDrawables.MangaSpeechDrawable(dp));
        speechWrap.setPadding(px(20), px(10), px(14), px(12));

        TextView tvSfx = new TextView(this);
        tvSfx.setText("「 キラキラ☆ AMIAXF'S COZY WOA LAB! 」");
        tvSfx.setTextColor(MangaDrawables.PINK);
        tvSfx.setTypeface(Typeface.DEFAULT_BOLD);
        tvSfx.setTextSize(11f);
        speechWrap.addView(tvSfx);

        tvSpeech = new TextView(this);
        tvSpeech.setText("Hiii~ Scanning your Redmi 8 (olive) & Win11 microSD right now... chotto matte ne~ ♡");
        tvSpeech.setTextColor(MangaDrawables.INK);
        tvSpeech.setTypeface(Typeface.DEFAULT_BOLD);
        tvSpeech.setTextSize(12.5f);
        tvSpeech.setPadding(0, px(3), 0, 0);
        speechWrap.addView(tvSpeech);

        hero.addView(speechWrap, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        root.addView(hero, lpMargin(0, 0, 0, 14));

        // === PANEL 1: SYSTEM & STORAGE STATUS ===
        LinearLayout pStatus = createMangaPanel("CH.1 // ステータス • SYSTEM CHECK ☆", MangaDrawables.GREEN);

        LinearLayout rowDev = new LinearLayout(this);
        rowDev.setOrientation(LinearLayout.HORIZONTAL);
        rowDev.setGravity(Gravity.CENTER_VERTICAL);

        TextView tvDev = new TextView(this);
        tvDev.setText("DEVICE: " + Build.MODEL + " (" + Build.DEVICE + ")");
        tvDev.setTextColor(MangaDrawables.INK);
        tvDev.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        tvDev.setTextSize(11.5f);
        rowDev.addView(tvDev, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        tvRootBadge = new TextView(this);
        tvRootBadge.setText(" PROBING SU~ ");
        tvRootBadge.setTextColor(Color.WHITE);
        tvRootBadge.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        tvRootBadge.setTextSize(10f);
        tvRootBadge.setPadding(px(6), px(3), px(6), px(3));
        GradientDrawable rbBg = new GradientDrawable();
        rbBg.setColor(MangaDrawables.SLATE);
        rbBg.setCornerRadius(px(4));
        rbBg.setStroke(px(1.5f), MangaDrawables.INK);
        tvRootBadge.setBackground(rbBg);
        rowDev.addView(tvRootBadge);
        pStatus.addView(rowDev, lpMargin(0, 4, 0, 6));

        tvWinPath = new TextView(this);
        tvWinPath.setText("WIN11 microSD: Looking for your cozy NTFS drive...");
        tvWinPath.setTextColor(MangaDrawables.SLATE);
        tvWinPath.setTypeface(Typeface.MONOSPACE);
        tvWinPath.setTextSize(11f);
        pStatus.addView(tvWinPath, lpMargin(0, 0, 0, 4));

        // Manga thick-bordered storage bar
        LinearLayout barTrack = new LinearLayout(this);
        barTrack.setOrientation(LinearLayout.HORIZONTAL);
        GradientDrawable trackBg = new GradientDrawable();
        trackBg.setColor(MangaDrawables.PINK_SOFT);
        trackBg.setStroke(px(2), MangaDrawables.INK);
        trackBg.setCornerRadius(px(4));
        barTrack.setBackground(trackBg);
        barTrack.setPadding(px(2), px(2), px(2), px(2));

        storageBarFill = new View(this);
        GradientDrawable fillBg = new GradientDrawable();
        fillBg.setColor(MangaDrawables.PINK);
        fillBg.setCornerRadius(px(2));
        storageBarFill.setBackground(fillBg);
        barTrack.addView(storageBarFill, new LinearLayout.LayoutParams(0, px(12), 0.5f));
        barTrack.addView(new View(this), new LinearLayout.LayoutParams(0, px(12), 0.5f));
        pStatus.addView(barTrack, lpMargin(0, 2, 0, 4));

        tvStorageText = new TextView(this);
        tvStorageText.setText("NTFS Space: --");
        tvStorageText.setTextColor(MangaDrawables.INK);
        tvStorageText.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        tvStorageText.setTextSize(11f);
        pStatus.addView(tvStorageText, lpMargin(0, 0, 0, 4));

        tvRecoveryStatus = new TextView(this);
        tvRecoveryStatus.setText("Recovery Slot: Checking...");
        tvRecoveryStatus.setTextColor(MangaDrawables.INK);
        tvRecoveryStatus.setTypeface(Typeface.MONOSPACE);
        tvRecoveryStatus.setTextSize(11f);
        pStatus.addView(tvRecoveryStatus);

        root.addView(pStatus, lpMargin(0, 0, 0, 14));

        // === PANEL 2: BOOT LAUNCHER ===
        LinearLayout pLaunch = createMangaPanel("CH.2 // いくぞー!! • LAUNCH WINDOWS ♡", MangaDrawables.PINK);

        pLaunch.addView(createMangaButton(
            "▶  BOOT TO WINDOWS 11 ☆",
            "Jump into AmiaXf UEFI v3.16 -> Win11 ARM64! (Asks confirmation~)",
            MangaDrawables.PINK, Color.WHITE,
            v -> onBootWindowsClick()
        ), lpMargin(0, 6, 0, 10));

        pLaunch.addView(createMangaButton(
            "⚡  REBOOT TO FASTBOOT ♪",
            "Safe tethered mode for PC 'fastboot boot' (Asks confirmation~)",
            MangaDrawables.GREEN, MangaDrawables.INK,
            v -> onRebootFastbootClick()
        ), lpMargin(0, 0, 0, 2));

        root.addView(pLaunch, lpMargin(0, 0, 0, 14));

        // === PANEL 3: DUAL-BOOT RECOVERY SLOT LAB ===
        LinearLayout pRec = createMangaPanel("CH.3 // デュアルブート • RECOVERY LAB", MangaDrawables.AMBER);

        TextView tvRecNote = new TextView(this);
        tvRecNote.setText("Pinky promise~ Android's /boot partition is 100% UNTOUCHED! Every button asks your confirmation first. Dual-boot uses /recovery only (Power+VolUp = Win11, Normal = Android) ♡");
        tvRecNote.setTextColor(MangaDrawables.SLATE);
        tvRecNote.setTextSize(11.5f);
        pRec.addView(tvRecNote, lpMargin(0, 2, 0, 8));

        pRec.addView(createMangaButton(
            "1. BACKUP CURRENT RECOVERY ♡",
            "Read-only backup of OrangeFox -> /sdcard/AmiaXfHelper/",
            MangaDrawables.CARD_BG, MangaDrawables.INK,
            v -> onBackupRecoveryClick()
        ), lpMargin(0, 0, 0, 8));

        pRec.addView(createMangaButton(
            "2. INSTALL AMIAXF UEFI v3.16 TO RECOVERY ☆",
            "Auto-backups first • ANDROID! verified • /recovery slot only!",
            MangaDrawables.PINK_SOFT, MangaDrawables.INK,
            v -> onInstallUefiToRecoveryClick()
        ), lpMargin(0, 0, 0, 8));

        pRec.addView(createMangaButton(
            "3. RESTORE ORANGEFOX RECOVERY ↩",
            "Bring back orangefox_backup.img whenever you miss it~",
            MangaDrawables.GREEN_SOFT, MangaDrawables.INK,
            v -> onRestoreOrangeFoxClick()
        ), lpMargin(0, 0, 0, 2));

        root.addView(pRec, lpMargin(0, 0, 0, 14));

        // === PANEL 4: DEV TOOLS & GUIDE ===
        LinearLayout pTools = createMangaPanel("CH.4 // ツール • DEV TOOLS & GUIDE ♪", MangaDrawables.INK);

        LinearLayout rowTools = new LinearLayout(this);
        rowTools.setOrientation(LinearLayout.HORIZONTAL);

        View btnLogs  = createMangaButton("📄 WIN11 LOGS", "Touch & Boot", MangaDrawables.CARD_BG, MangaDrawables.INK, v -> onShowWinLogsClick());
        View btnGuide = createMangaButton("📖 GUIDE ♡", "Dual-Boot Tips", MangaDrawables.CARD_BG, MangaDrawables.INK, v -> onShowGuideClick());
        LinearLayout.LayoutParams lpHalfL = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        lpHalfL.rightMargin = px(5);
        LinearLayout.LayoutParams lpHalfR = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        lpHalfR.leftMargin = px(5);
        rowTools.addView(btnLogs, lpHalfL);
        rowTools.addView(btnGuide, lpHalfR);
        pTools.addView(rowTools, lpMargin(0, 4, 0, 8));

        pTools.addView(createMangaButton(
            "↻  REFRESH STATUS ☆",
            "Re-scan Root, microSD NTFS & Recovery slot~",
            MangaDrawables.GREEN_SOFT, MangaDrawables.INK,
            v -> refreshSystemStatus()
        ), lpMargin(0, 0, 0, 8));

        tvActionLog = new TextView(this);
        tvActionLog.setText("[AMIAXF-LOG] Cozy & safe~ Zero partitions are ever modified without your confirmation!");
        tvActionLog.setTextColor(MangaDrawables.INK);
        tvActionLog.setTypeface(Typeface.MONOSPACE);
        tvActionLog.setTextSize(10.5f);
        tvActionLog.setPadding(px(8), px(6), px(8), px(6));
        GradientDrawable logBg = new GradientDrawable();
        logBg.setColor(MangaDrawables.PAPER);
        logBg.setStroke(px(1.5f), MangaDrawables.INK);
        logBg.setCornerRadius(px(4));
        tvActionLog.setBackground(logBg);
        pTools.addView(tvActionLog);

        root.addView(pTools, lpMargin(0, 0, 0, 10));

        TextView tvFooter = new TextView(this);
        tvFooter.setText("HANDCRAFTED WITH ♡ BY AMIAXF • BASED ON PROJECT SILICIUM • REDMI 8");
        tvFooter.setTextColor(MangaDrawables.SLATE);
        tvFooter.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        tvFooter.setTextSize(9.2f);
        tvFooter.setGravity(Gravity.CENTER);
        root.addView(tvFooter, lpMargin(0, 4, 0, 8));

        return scroll;
    }

    private LinearLayout createMangaPanel(String chapterTitle, int accentColor) {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setBackground(new MangaDrawables.MangaPanelDrawable(dp, MangaDrawables.CARD_BG, accentColor));
        panel.setPadding(px(12), px(14), px(16), px(16));

        TextView tag = new TextView(this);
        tag.setText(" " + chapterTitle + " ");
        tag.setTextColor(Color.WHITE);
        tag.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
        tag.setTextSize(10.8f);
        tag.setPadding(px(6), px(3), px(6), px(3));
        GradientDrawable tagBg = new GradientDrawable();
        tagBg.setColor(MangaDrawables.INK);
        tagBg.setCornerRadius(px(3));
        tag.setBackground(tagBg);
        LinearLayout.LayoutParams lpTag = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lpTag.bottomMargin = px(6);
        panel.addView(tag, lpTag);
        return panel;
    }

    private View createMangaButton(String title, String sub, int bgColor, int textColor, View.OnClickListener l) {
        LinearLayout btn = new LinearLayout(this);
        btn.setOrientation(LinearLayout.VERTICAL);
        btn.setClickable(true);
        btn.setFocusable(true);
        btn.setBackground(new MangaDrawables.MangaButtonDrawable(dp, bgColor));
        btn.setPadding(px(14), px(10), px(16), px(13));
        btn.setOnClickListener(l);

        TextView t1 = new TextView(this);
        t1.setText(title);
        t1.setTextColor(textColor);
        t1.setTypeface(Typeface.DEFAULT_BOLD);
        t1.setTextSize(13.8f);
        btn.addView(t1);

        if (sub != null && !sub.isEmpty()) {
            TextView t2 = new TextView(this);
            t2.setText(sub);
            t2.setTextColor(textColor == Color.WHITE ? 0xFFFCE7F3 : MangaDrawables.SLATE);
            t2.setTextSize(11f);
            t2.setPadding(0, px(2), 0, 0);
            btn.addView(t2);
        }
        return btn;
    }

    private LinearLayout.LayoutParams lpMargin(int l, int t, int r, int b) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.setMargins(px(l), px(t), px(r), px(b));
        return lp;
    }

    private void logLine(String msg) {
        runOnUiThread(() -> tvActionLog.setText("[AMIAXF-LOG] " + msg));
    }

    private static final String PUBLIC_WORK_DIR = "/sdcard/AmiaXfHelper";

    private String getBackupPath() {
        return PUBLIC_WORK_DIR + "/" + BACKUP_REC_NAME;
    }

    private File getAppPrivateDir() {
        File d = getCacheDir();
        if (!d.exists()) d.mkdirs();
        return d;
    }

    private long getFileSizeSu(String path) {
        CmdResult r = runSu("stat -c %s \"" + path + "\" 2>/dev/null || wc -c < \"" + path + "\" 2>/dev/null");
        if (r.code == 0 && r.out != null) {
            try {
                return Long.parseLong(r.out.trim().split("\\s+")[0]);
            } catch (Exception ignored) {}
        }
        File f = new File(path);
        return f.exists() ? f.length() : 0L;
    }

    private boolean verifyAndroidBootMagicSu(String path) {
        CmdResult r = runSu("head -c 8 \"" + path + "\" 2>/dev/null");
        if (r.code == 0 && r.out != null && r.out.startsWith("ANDROID!")) return true;
        return verifyAndroidBootMagic(new File(path));
    }

    private String getDeviceCodename() {
        String prop = "";
        try {
            Process p = new ProcessBuilder("getprop", "ro.product.device").redirectErrorStream(true).start();
            BufferedReader br = new BufferedReader(new InputStreamReader(p.getInputStream()));
            String line = br.readLine();
            p.waitFor();
            if (line != null) prop = line.trim();
        } catch (Exception ignored) {}
        if (!prop.isEmpty()) return prop;
        return Build.DEVICE == null ? "" : Build.DEVICE.trim();
    }

    private long getRecoveryPartitionSizeBytes() {
        CmdResult r = runSu("blockdev --getsize64 " + RECOVERY_DEV + " 2>/dev/null");
        if (r.code == 0 && r.out != null) {
            try {
                return Long.parseLong(r.out.trim().split("\\s+")[0]);
            } catch (Exception ignored) {}
        }
        return -1L;
    }

    private static final class CmdResult {
        final int code;
        final String out;
        CmdResult(int c, String o) { code = c; out = o; }
    }

    private CmdResult runSu(String cmd) {
        try {
            Process p = new ProcessBuilder("su", "-c", cmd).redirectErrorStream(true).start();
            BufferedReader br = new BufferedReader(new InputStreamReader(p.getInputStream()));
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) {
                if (sb.length() < 16384) sb.append(line).append('\n');
            }
            int rc = p.waitFor();
            return new CmdResult(rc, sb.toString().trim());
        } catch (Exception e) {
            return new CmdResult(-1, e.getMessage() == null ? "su unavailable" : e.getMessage());
        }
    }

    private void refreshSystemStatus() {
        logLine("Checking Root (read-only), microSD NTFS & Recovery slot~");
        bg.execute(() -> {
            // Read-only checks ONLY — never writes or reboots on startup!
            CmdResult rId = runSu("id");
            boolean rooted = (rId.code == 0 && rId.out.contains("uid=0"));

            String foundWin = null;
            File storageDir = new File("/storage");
            File[] vols = storageDir.listFiles();
            if (vols != null) {
                for (File v : vols) {
                    String n = v.getName();
                    if ("emulated".equals(n) || "self".equals(n)) continue;
                    File sysHive = new File(v, "Windows/System32/config/SYSTEM");
                    if (sysHive.exists()) {
                        foundWin = v.getAbsolutePath();
                        break;
                    }
                }
            }
            if (foundWin == null && rooted) {
                CmdResult rFind = runSu("for d in /storage/*; do [ -f \"$d/Windows/System32/config/SYSTEM\" ] && echo \"$d\" && break; done");
                if (rFind.code == 0 && rFind.out.startsWith("/storage/")) {
                    foundWin = rFind.out.trim();
                }
            }

            long totalMb = 0, freeMb = 0, usedMb = 0;
            if (foundWin != null) {
                try {
                    StatFs sf = new StatFs(foundWin);
                    long total = sf.getTotalBytes();
                    long avail = sf.getAvailableBytes();
                    totalMb = total / (1024L * 1024L);
                    freeMb  = avail / (1024L * 1024L);
                    usedMb  = Math.max(0, totalMb - freeMb);
                } catch (Exception ignored) {}
                if (totalMb == 0 && rooted) {
                    CmdResult rDf = runSu("df -k \"" + foundWin + "\" 2>/dev/null | tail -n 1");
                    if (rDf.code == 0 && rDf.out != null) {
                        String[] parts = rDf.out.trim().split("\\s+");
                        if (parts.length >= 4) {
                            try {
                                totalMb = Long.parseLong(parts[1]) / 1024L;
                                usedMb  = Long.parseLong(parts[2]) / 1024L;
                                freeMb  = Long.parseLong(parts[3]) / 1024L;
                            } catch (Exception ignored) {}
                        }
                    }
                }
            }

            boolean hasBackup;
            if (rooted) {
                hasBackup = getFileSizeSu(getBackupPath()) > 1024L * 1024L;
            } else {
                File bakFile = new File(getBackupPath());
                hasBackup = bakFile.exists() && bakFile.length() > 1024L * 1024L;
            }
            boolean hasUefiRec = false;
            if (rooted) {
                CmdResult rProbe = runSu("head -c 4096 " + RECOVERY_DEV + " 2>/dev/null | sha256sum");
                String outLow = (rProbe.code == 0 && rProbe.out != null) ? rProbe.out.toLowerCase() : "";
                hasUefiRec = outLow.contains(UEFI_HDR_SHA256) || outLow.contains(UEFI_HDR_LEGACY);
            }

            final boolean fRoot = rooted;
            final String fWin = foundWin;
            final long fTot = totalMb, fUsed = usedMb, fFree = freeMb;
            final boolean fBak = hasBackup, fUefi = hasUefiRec;

            runOnUiThread(() -> {
                isRooted = fRoot;
                winRootPath = fWin;
                uefiInRecovery = fUefi;

                GradientDrawable rb = new GradientDrawable();
                rb.setCornerRadius(px(4));
                rb.setStroke(px(1.5f), MangaDrawables.INK);
                if (fRoot) {
                    tvRootBadge.setText(" ROOT: OK ♡ ");
                    rb.setColor(MangaDrawables.GREEN);
                } else {
                    tvRootBadge.setText(" NO ROOT (T_T) ");
                    rb.setColor(MangaDrawables.PINK);
                }
                tvRootBadge.setBackground(rb);

                if (fWin != null) {
                    tvWinPath.setText("WIN11 NTFS: " + fWin + " (FOUND ☆)");
                    tvWinPath.setTextColor(MangaDrawables.GREEN);
                    if (fTot > 0) {
                        float ratio = Math.min(1f, Math.max(0.05f, (float) fUsed / (float) fTot));
                        ((LinearLayout.LayoutParams) storageBarFill.getLayoutParams()).weight = ratio;
                        LinearLayout parent = (LinearLayout) storageBarFill.getParent();
                        ((LinearLayout.LayoutParams) parent.getChildAt(1).getLayoutParams()).weight = 1f - ratio;
                        parent.requestLayout();
                        tvStorageText.setText(String.format("Used: %.2f GB / %.2f GB  (%.2f GB Free!)",
                            fUsed / 1024.0, fTot / 1024.0, fFree / 1024.0));
                    }
                } else {
                    tvWinPath.setText("WIN11 NTFS: Not detected in /storage/*");
                    tvWinPath.setTextColor(MangaDrawables.PINK);
                    tvStorageText.setText("Make sure your Windows 11 microSD is mounted~");
                }

                String slotTxt = fUefi ? "AmiaXf UEFI v3.16 (READY ♡)" : (fRoot ? "OrangeFox / Standard Recovery" : "Root needed to inspect");
                String bakTxt  = fBak ? "OrangeFox Backup: SAFE & SAVED ♡" : "OrangeFox Backup: Not backed up yet";
                tvRecoveryStatus.setText("Recovery Slot: " + slotTxt + "\n" + bakTxt);

                if (fRoot && fUefi && fWin != null) {
                    tvSpeech.setText("Yatta~!! Everything is sparkling ready! Tap BOOT TO WINDOWS 11 whenever you wanna dive in~ ☆");
                } else if (fRoot && fWin != null) {
                    tvSpeech.setText("Root & Win11 microSD detected~ ♡ Install AmiaXf UEFI to /recovery below for 1-tap dual-boot, or use Fastboot!");
                } else if (fWin != null) {
                    tvSpeech.setText("Win11 microSD looks super cozy~ ♪ Grant root (Magisk/KSU) for 1-tap boot, or use tethered PC Fastboot!");
                } else {
                    tvSpeech.setText("Welcome to AmiaXf's WoA Lab~ ♡ Check your microSD & root status below!");
                }
                logLine("All clear~ Root=" + fRoot + " | Win11=" + (fWin != null) + " | UefiInRec=" + fUefi + " (read-only)");
            });
        });
    }

    private void onBootWindowsClick() {
        if (!isRooted) {
            showInfoDialog("Root Needed for 1-Tap Boot (>_<)",
                "AmiaXf Helper doesn't have root (su) permission yet~\n\n" +
                "No worries! You still have 2 super easy ways:\n" +
                "1. If AmiaXf UEFI is in /recovery: power off & hold Power + Volume Up!\n" +
                "2. Tethered PC Mode: plug into PC and run:\n" +
                "   adb reboot bootloader\n" +
                "   fastboot boot mu-silicium-olive.img");
            return;
        }
        if (!uefiInRecovery) {
            new AlertDialog.Builder(this)
                .setTitle("Chotto matte~! UEFI Isn't in /recovery Yet")
                .setMessage("Your /recovery slot currently holds OrangeFox (not AmiaXf UEFI v3.16).\n\n" +
                    "Install AmiaXf UEFI to /recovery in CH.3 first (it auto-backups OrangeFox & never touches Android /boot!), or do you still want to reboot into current Recovery?")
                .setPositiveButton("Yes, Reboot Recovery", (d, w) -> execReboot("reboot recovery", "Rebooting to Recovery~"))
                .setNegativeButton("Cancel", null)
                .show();
            return;
        }
        new AlertDialog.Builder(this)
            .setTitle("▶ Confirm Boot to Windows 11? ☆")
            .setMessage("Your Redmi 8 will cleanly sync & reboot into AmiaXf UEFI v3.16 (/recovery) and auto-boot Windows 11 21H2 ARM64!\n\n" +
                "To return to Android later, just Shut down or Restart normally inside Windows 11~ ♡")
            .setPositiveButton("IKUZO! Boot Win11 ♡", (d, w) -> execReboot("reboot recovery", "Launching AmiaXf UEFI -> Windows 11~ ☆"))
            .setNegativeButton("Cancel", null)
            .show();
    }

    private void onRebootFastbootClick() {
        if (!isRooted) {
            showInfoDialog("Fastboot Mode (No Root)",
                "Power off your phone and hold Power + Volume Down to enter Fastboot, or run 'adb reboot bootloader' from PC~ ♪");
            return;
        }
        new AlertDialog.Builder(this)
            .setTitle("⚡ Confirm Reboot to Fastboot?")
            .setMessage("This will reboot your Redmi 8 into Fastboot mode for tethered PC 'fastboot boot mu-silicium-olive.img'~")
            .setPositiveButton("Yes, Reboot Fastboot", (d, w) -> execReboot("reboot bootloader", "Heading to Fastboot~ ♪"))
            .setNegativeButton("Cancel", null)
            .show();
    }

    private void execReboot(String cmd, String toastMsg) {
        Toast.makeText(this, toastMsg, Toast.LENGTH_SHORT).show();
        logLine(toastMsg);
        bg.execute(() -> {
            CmdResult r = runSu("sync && " + cmd);
            if (r.code != 0) {
                runOnUiThread(() -> showInfoDialog("Reboot Failed (T_T)", r.out));
            }
        });
    }

    private void onBackupRecoveryClick() {
        if (!isRooted) {
            showInfoDialog("Root Needed ♡", "Backing up the /recovery partition from Android requires root access (Magisk / KernelSU).");
            return;
        }
        new AlertDialog.Builder(this)
            .setTitle("Confirm Read-Only Recovery Backup? ♡")
            .setMessage("This will safely copy your current /recovery partition (OrangeFox) to:\n" +
                "/sdcard/AmiaXfHelper/orangefox_backup.img\n\nNothing will be modified or erased~")
            .setPositiveButton("Yes, Backup Now!", (d, w) -> doBackupRecovery())
            .setNegativeButton("Cancel", null)
            .show();
    }

    private void doBackupRecovery() {
        logLine("Backing up /recovery safely (read-only)...");
        bg.execute(() -> {
            String outPath = getBackupPath();
            CmdResult r = runSu("mkdir -p \"" + PUBLIC_WORK_DIR + "\" && dd if=" + RECOVERY_DEV + " of=\"" + outPath + "\" bs=4096 && sync");
            boolean okMagic = verifyAndroidBootMagicSu(outPath);
            long sizeBytes = getFileSizeSu(outPath);
            runOnUiThread(() -> {
                if (r.code == 0 && okMagic && sizeBytes > 1024L * 1024L) {
                    showInfoDialog("Yatta~! Backup Complete! ♡",
                        "Your recovery image was safely backed up & verified (ANDROID! header OK):\n\n" +
                        outPath + "\nSize: " + (sizeBytes / (1024L * 1024L)) + " MB");
                    refreshSystemStatus();
                } else {
                    showInfoDialog("Backup Failed (>_<)", "Exit code: " + r.code + "\nSize: " + sizeBytes + "\n" + r.out);
                }
            });
        });
    }

    private void onInstallUefiToRecoveryClick() {
        if (!isRooted) {
            showInfoDialog("Root Needed ♡", "Installing AmiaXf UEFI to /recovery from inside Android requires root access (Magisk / KernelSU).");
            return;
        }
        String dev = getDeviceCodename();
        if (!EXPECTED_DEVICE.equalsIgnoreCase(dev)) {
            showInfoDialog("Unsupported Device Blocked! (>_<)",
                "Safety guard triggered: detected ro.product.device = '" + dev + "'.\n\n" +
                "AmiaXf UEFI v3.16 is ONLY for Xiaomi Redmi 8 (codename: olive). " +
                "Flashing on Redmi 8A (olivelite) or other devices is blocked to prevent damaging /recovery!");
            return;
        }
        new AlertDialog.Builder(this)
            .setTitle("Confirm: Install AmiaXf UEFI v3.16 to /recovery? ☆")
            .setMessage("Safety checklist before proceeding (device verified: olive):\n" +
                "1. Verifies /recovery block size (>= 64 MB) & auto-backups your current recovery to /sdcard/AmiaXfHelper/orangefox_backup.img first.\n" +
                "2. Verifies bundled mu-silicium-olive.img v3.16 (1.2 MB, ANDROID! header).\n" +
                "3. Writes ONLY to " + RECOVERY_DEV + " & verifies SHA-256 readback.\n\n" +
                "Note: This replaces your normal recovery (OrangeFox/TWRP) until you restore it, and stock MIUI may overwrite /recovery automatically on reboot. Ready?")
            .setPositiveButton("Confirm & Install ☆", (d, w) -> doInstallUefiToRecovery())
            .setNegativeButton("Cancel", null)
            .show();
    }

    private void doInstallUefiToRecovery() {
        logLine("Checking device codename & /recovery partition size...");
        bg.execute(() -> {
            try {
                String dev = getDeviceCodename();
                if (!EXPECTED_DEVICE.equalsIgnoreCase(dev)) {
                    runOnUiThread(() -> showInfoDialog("Aborted Safely!",
                        "Device mismatch: expected 'olive', got '" + dev + "'. Nothing was written."));
                    return;
                }
                long recSize = getRecoveryPartitionSizeBytes();
                if (recSize < MIN_REC_BYTES) {
                    runOnUiThread(() -> showInfoDialog("Aborted Safely!",
                        "Unexpected /recovery partition size (" + recSize + " bytes; expected >= " + MIN_REC_BYTES + " bytes). Nothing was written."));
                    return;
                }
                String bakPath = getBackupPath();
                if (getFileSizeSu(bakPath) < 1024L * 1024L || !verifyAndroidBootMagicSu(bakPath)) {
                    runOnUiThread(() -> logLine("Auto-backing up current recovery first~"));
                    CmdResult rb = runSu("mkdir -p \"" + PUBLIC_WORK_DIR + "\" && dd if=" + RECOVERY_DEV + " of=\"" + bakPath + "\" bs=4096 && sync");
                    if (rb.code != 0 || !verifyAndroidBootMagicSu(bakPath)) {
                        runOnUiThread(() -> showInfoDialog("Aborted Safely!", "Auto-backup failed, so nothing was written~\n" + rb.out));
                        return;
                    }
                }
                File uefiFile = new File(getAppPrivateDir(), EXTRACTED_UEFI);
                try (InputStream in = getAssets().open(UEFI_ASSET_NAME);
                     FileOutputStream fos = new FileOutputStream(uefiFile)) {
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = in.read(buf)) > 0) fos.write(buf, 0, n);
                }
                if (!verifyAndroidBootMagic(uefiFile) || uefiFile.length() > recSize || uefiFile.length() != UEFI_EXACT_SIZE) {
                    runOnUiThread(() -> showInfoDialog("Verification Failed", "Bundled UEFI image failed ANDROID! header or exact size check."));
                    return;
                }
                runOnUiThread(() -> logLine("Writing AmiaXf UEFI v3.16 to /recovery slot..."));
                CmdResult rf = runSu("dd if=\"" + uefiFile.getAbsolutePath() + "\" of=" + RECOVERY_DEV + " bs=4096 && sync");
                CmdResult rv = runSu("head -c " + UEFI_EXACT_SIZE + " " + RECOVERY_DEV + " 2>/dev/null | sha256sum");
                boolean shaOk = rv.code == 0 && rv.out != null && rv.out.toLowerCase().contains(UEFI_FULL_SHA256);
                runOnUiThread(() -> {
                    if (rf.code == 0 && shaOk) {
                        showInfoDialog("Yatta~!! Dual-Boot Activated! ♡",
                            "AmiaXf UEFI v3.16 is now installed & SHA-256 verified in /recovery!\n\n" +
                            "• Tap 'BOOT TO WINDOWS 11' right here, OR\n" +
                            "• Hold Power + Volume Up from powered-off to launch Windows 11!\n" +
                            "• Normal power-on / Windows Reboot always returns to Android~ ☆");
                        refreshSystemStatus();
                    } else if (rf.code == 0) {
                        showInfoDialog("Verify Warning (>_<)", "Write finished but SHA-256 readback mismatch:\n" + rv.out);
                    } else {
                        showInfoDialog("Write Failed (>_<)", rf.out);
                    }
                });
            } catch (Exception e) {
                runOnUiThread(() -> showInfoDialog("Error", String.valueOf(e.getMessage())));
            }
        });
    }

    private void onRestoreOrangeFoxClick() {
        if (!isRooted) {
            showInfoDialog("Root Needed ♡", "Restoring /recovery from inside Android requires root access (su).");
            return;
        }
        logLine("Checking OrangeFox backup file~");
        bg.execute(() -> {
            String bakPath = getBackupPath();
            long bakSize = getFileSizeSu(bakPath);
            boolean valid = bakSize > 1024L * 1024L && verifyAndroidBootMagicSu(bakPath);
            runOnUiThread(() -> {
                if (!valid) {
                    showInfoDialog("Backup Not Found (>_<)",
                        "No verified backup found at:\n" + bakPath +
                        "\n\nCopy your recovery.img / orangefox.img there if you'd like to restore from the app~");
                    return;
                }
                new AlertDialog.Builder(this)
                    .setTitle("Confirm: Restore OrangeFox Recovery? ↩")
                    .setMessage("This will restore " + BACKUP_REC_NAME + " (" + (bakSize / (1024L * 1024L)) + " MB) back to /recovery.\nProceed?")
                    .setPositiveButton("Yes, Restore ♡", (d, w) -> {
                        logLine("Restoring OrangeFox to /recovery...");
                        bg.execute(() -> {
                            CmdResult r = runSu("dd if=\"" + bakPath + "\" of=" + RECOVERY_DEV + " bs=4096 && sync");
                            runOnUiThread(() -> {
                                if (r.code == 0) {
                                    showInfoDialog("Welcome Back, OrangeFox! ♡", "OrangeFox Recovery has been restored cleanly to /recovery~");
                                    refreshSystemStatus();
                                } else {
                                    showInfoDialog("Restore Failed (T_T)", r.out);
                                }
                            });
                        });
                    })
                    .setNegativeButton("Cancel", null)
                    .show();
            });
        });
    }

    private void onShowWinLogsClick() {
        if (winRootPath == null) {
            showInfoDialog("microSD Not Detected (>_<)", "Windows 11 NTFS partition wasn't found under /storage/*. Tap Refresh Status first~");
            return;
        }
        logLine("Reading Windows 11 logs from microSD~");
        bg.execute(() -> {
            StringBuilder sb = new StringBuilder();
            String touchLog = winRootPath + "/Windows/Temp/AmiaXfTouch.log";
            String setupErr = winRootPath + "/Windows/Panther/setuperr.log";
            String ntbtPath = winRootPath + "/Windows/ntbtlog.txt";
            sb.append("=== AmiaXfTouch.log (v2 Multi-Touch) ===\n");
            sb.append(readLogSmart(touchLog, 2000));
            sb.append("\n\n=== Panther/setuperr.log ===\n");
            sb.append(readLogSmart(setupErr, 2000));
            sb.append("\n\n=== ntbtlog.txt ===\n");
            long ntbtSize = isRooted ? getFileSizeSu(ntbtPath) : (new File(ntbtPath).exists() ? new File(ntbtPath).length() : 0L);
            if (ntbtSize > 0) {
                sb.append("Size: ").append(ntbtSize).append(" bytes (present & healthy ♡)");
            } else {
                sb.append("(not created yet)");
            }
            String txt = sb.toString();
            runOnUiThread(() -> showInfoDialog("📄 Windows 11 Logs (microSD)", txt));
        });
    }

    private String readLogSmart(String path, int maxBytes) {
        if (isRooted) {
            CmdResult r = runSu("[ -f \"" + path + "\" ] && head -c " + maxBytes + " \"" + path + "\" || echo '(not generated yet~)'");
            if (r.code == 0 && r.out != null && !r.out.isEmpty()) return r.out;
        }
        return readSmallFile(new File(path), maxBytes);
    }

    private void onShowGuideClick() {
        showInfoDialog("📖 AmiaXf's Dual-Boot Cheat Sheet ♡",
            "☆ 1. PC-Free Dual-Boot (Root + /recovery Slot):\n" +
            "   • Tap 'Backup Current Recovery' first (safety first~!).\n" +
            "   • Tap 'Install AmiaXf UEFI v3.16 to Recovery'.\n" +
            "   • Tap 'BOOT TO WINDOWS 11' (or hold Power + Vol Up when powered off!).\n" +
            "   • Shut down / Restart in Windows 11 -> automatically boots back to Android!\n\n" +
            "☆ 2. Tethered PC Mode (Zero Root / Zero Flash):\n" +
            "   • Enter Fastboot (Power + Vol Down).\n" +
            "   • Run on PC: fastboot boot mu-silicium-olive.img\n\n" +
            "☆ 3. Cozy Safety Rules:\n" +
            "   • Granting root ONLY lets the app check status — it NEVER flashes or reboots until you tap & confirm!\n" +
            "   • Always shut down Windows 11 via Start -> Power -> Shut down so NTFS stays sparkly clean ♡");
    }

    private boolean verifyAndroidBootMagic(File f) {
        if (!f.exists() || f.length() < 4096) return false;
        try (FileInputStream fis = new FileInputStream(f)) {
            byte[] hdr = new byte[8];
            if (fis.read(hdr) != 8) return false;
            return "ANDROID!".equals(new String(hdr, "US-ASCII"));
        } catch (Exception e) {
            return false;
        }
    }

    private String readSmallFile(File f, int maxBytes) {
        if (!f.exists()) return "(not generated yet~)";
        try (FileInputStream fis = new FileInputStream(f)) {
            byte[] buf = new byte[(int) Math.min(f.length(), maxBytes)];
            int n = fis.read(buf);
            if (n <= 0) return "(empty)";
            return new String(buf, 0, n, "UTF-8").trim();
        } catch (Exception e) {
            return "(unable to read: " + e.getMessage() + ")";
        }
    }

    private void showInfoDialog(String title, String msg) {
        new AlertDialog.Builder(this)
            .setTitle(title)
            .setMessage(msg)
            .setPositiveButton("Got it! ♡", null)
            .show();
    }
}
