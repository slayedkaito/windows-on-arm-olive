#ifndef _OLIVE_DOOM_H_
#define _OLIVE_DOOM_H_

// AmiaXf DOOM (E1M1: Hangar) - Pure Integer Fixed-Point 3D Raycaster Easter Egg for Redmi 8 UEFI
// Uses 0 floating-point instructions, dynamic framebuffer allocation, and full hold-to-move touch controls!

#define DOOM_COLS      160
#define DOOM_H         200
#define DOOM_DISP_W    640
#define DOOM_DISP_H    400
#define DOOM_VP_X      40
#define DOOM_VP_Y      184
#define DOOM_MAP_SZ    16
#define DOOM_MAX_ENT   9

STATIC CONST INT32 mDoomSin[256] = {
      0,   101,   201,   301,   401,   501,   601,   700,   799,   897,   995,  1092,  1189,  1285,  1380,  1474,
   1567,  1660,  1751,  1842,  1931,  2019,  2106,  2191,  2276,  2359,  2440,  2520,  2598,  2675,  2751,  2824,
   2896,  2967,  3035,  3102,  3166,  3229,  3290,  3349,  3406,  3461,  3513,  3564,  3612,  3659,  3703,  3745,
   3784,  3822,  3857,  3889,  3920,  3948,  3973,  3996,  4017,  4036,  4052,  4065,  4076,  4085,  4091,  4095,
   4096,  4095,  4091,  4085,  4076,  4065,  4052,  4036,  4017,  3996,  3973,  3948,  3920,  3889,  3857,  3822,
   3784,  3745,  3703,  3659,  3612,  3564,  3513,  3461,  3406,  3349,  3290,  3229,  3166,  3102,  3035,  2967,
   2896,  2824,  2751,  2675,  2598,  2520,  2440,  2359,  2276,  2191,  2106,  2019,  1931,  1842,  1751,  1660,
   1567,  1474,  1380,  1285,  1189,  1092,   995,   897,   799,   700,   601,   501,   401,   301,   201,   101,
      0,  -101,  -201,  -301,  -401,  -501,  -601,  -700,  -799,  -897,  -995, -1092, -1189, -1285, -1380, -1474,
  -1567, -1660, -1751, -1842, -1931, -2019, -2106, -2191, -2276, -2359, -2440, -2520, -2598, -2675, -2751, -2824,
  -2896, -2967, -3035, -3102, -3166, -3229, -3290, -3349, -3406, -3461, -3513, -3564, -3612, -3659, -3703, -3745,
  -3784, -3822, -3857, -3889, -3920, -3948, -3973, -3996, -4017, -4036, -4052, -4065, -4076, -4085, -4091, -4095,
  -4096, -4095, -4091, -4085, -4076, -4065, -4052, -4036, -4017, -3996, -3973, -3948, -3920, -3889, -3857, -3822,
  -3784, -3745, -3703, -3659, -3612, -3564, -3513, -3461, -3406, -3349, -3290, -3229, -3166, -3102, -3035, -2967,
  -2896, -2824, -2751, -2675, -2598, -2520, -2440, -2359, -2276, -2191, -2106, -2019, -1931, -1842, -1751, -1660,
  -1567, -1474, -1380, -1285, -1189, -1092,  -995,  -897,  -799,  -700,  -601,  -501,  -401,  -301,  -201,  -101,
};

STATIC INT32 DoomSin (IN INT32 A) { return mDoomSin[A & 255]; }
STATIC INT32 DoomCos (IN INT32 A) { return mDoomSin[(A + 64) & 255]; }
STATIC INT32 DoomAbs (IN INT32 V) { return (V < 0) ? -V : V; }

// E1M1 Hangar Map: 1=UAC Steel, 2=Crimson Brick, 3=Pink Cyber Neon, 4=Emerald Exit Gate
STATIC CONST UINT8 mDoomMap[DOOM_MAP_SZ][DOOM_MAP_SZ] = {
  { 1,1,1,1,1,1,1,3,3,1,1,1,1,1,1,1 },
  { 1,0,0,0,0,0,0,0,0,0,0,0,2,0,0,1 },
  { 1,0,0,0,0,0,0,0,0,0,0,0,2,0,0,1 },
  { 1,0,0,2,2,0,0,0,0,0,3,0,0,0,0,1 },
  { 1,0,0,2,0,0,0,0,0,0,3,0,0,0,0,1 },
  { 1,0,0,0,0,0,3,0,0,3,3,0,2,2,0,1 },
  { 1,0,0,0,0,0,0,0,0,0,0,0,0,2,0,1 },
  { 3,0,0,0,0,0,0,0,0,0,0,0,0,0,0,3 },
  { 3,0,0,0,0,0,0,0,0,0,0,0,0,0,0,3 },
  { 1,0,2,2,0,0,1,0,0,1,0,0,0,0,0,1 },
  { 1,0,2,0,0,0,1,0,0,1,0,0,3,3,0,1 },
  { 1,0,0,0,0,0,0,0,0,0,0,0,0,3,0,1 },
  { 1,0,0,0,0,0,0,0,0,0,0,0,0,0,0,1 },
  { 1,0,0,2,0,0,0,0,0,0,0,2,0,0,0,1 },
  { 1,0,0,2,0,0,0,0,0,0,0,2,0,0,4,1 },
  { 1,1,1,1,1,1,1,3,3,1,1,1,1,1,4,1 }
};

typedef struct {
  INT32   X;     // Q12
  INT32   Y;     // Q12
  UINT8   Type;  // 1=Imp Demon, 2=Medkit, 3=Ammo, 4=Exit Portal
  INT32   Hp;
  BOOLEAN Alive;
  UINT32  HitFlash;
} DOOM_ENT;

typedef struct {
  INT32    Px;
  INT32    Py;
  INT32    Ang;       // 0..255
  INT32    Hp;
  INT32    Ammo;
  INT32    Kills;
  INT32    TotalDemons;
  UINT32   FireTimer;
  UINT32   HurtFlash;
  UINT32   Tick;
  INT32    CenterWallDist;
  BOOLEAN  ShowMap;
  BOOLEAN  Won;
  BOOLEAN  Dead;
  DOOM_ENT Ent[DOOM_MAX_ENT];
} DOOM_STATE;

STATIC VOID
DoomInitState (
  OUT DOOM_STATE  *S
  )
{
  ZeroMem (S, sizeof (*S));
  S->Px          = 2 * 4096 + 2048;
  S->Py          = 2 * 4096 + 2048;
  S->Ang         = 24;
  S->Hp          = 100;
  S->Ammo        = 24;
  S->Kills       = 0;
  S->TotalDemons = 5;
  S->ShowMap     = TRUE;

  // 5 Imps / Demons
  S->Ent[0] = (DOOM_ENT){  7 * 4096 + 2048,  3 * 4096 + 2048, 1, 100, TRUE, 0 };
  S->Ent[1] = (DOOM_ENT){ 13 * 4096 + 2048,  3 * 4096 + 2048, 1, 100, TRUE, 0 };
  S->Ent[2] = (DOOM_ENT){  8 * 4096 + 2048,  8 * 4096 + 2048, 1, 100, TRUE, 0 };
  S->Ent[3] = (DOOM_ENT){  4 * 4096 + 2048, 12 * 4096 + 2048, 1, 100, TRUE, 0 };
  S->Ent[4] = (DOOM_ENT){ 12 * 4096 + 2048, 13 * 4096 + 2048, 1, 100, TRUE, 0 };
  // 2 Medkits
  S->Ent[5] = (DOOM_ENT){  2 * 4096 + 2048,  8 * 4096 + 2048, 2,   1, TRUE, 0 };
  S->Ent[6] = (DOOM_ENT){ 14 * 4096 + 2048,  8 * 4096 + 2048, 2,   1, TRUE, 0 };
  // 1 Ammo Crate
  S->Ent[7] = (DOOM_ENT){  8 * 4096 + 2048, 12 * 4096 + 2048, 3,   1, TRUE, 0 };
  // 1 Exit Portal near (14, 14)
  S->Ent[8] = (DOOM_ENT){ 14 * 4096 + 1024, 13 * 4096 + 2048, 4,   1, TRUE, 0 };
}

STATIC BOOLEAN
DoomCanWalk (
  IN INT32  Nx,
  IN INT32  Ny
  )
{
  INT32 Pad = 900;
  INT32 x0 = (Nx - Pad) >> 12, x1 = (Nx + Pad) >> 12;
  INT32 y0 = (Ny - Pad) >> 12, y1 = (Ny + Pad) >> 12;
  if (x0 < 0 || y0 < 0 || x1 >= DOOM_MAP_SZ || y1 >= DOOM_MAP_SZ) return FALSE;
  if (mDoomMap[y0][x0] != 0 || mDoomMap[y0][x1] != 0 || mDoomMap[y1][x0] != 0 || mDoomMap[y1][x1] != 0) return FALSE;
  return TRUE;
}

STATIC VOID
DoomMovePlayer (
  IN OUT DOOM_STATE  *S,
  IN     INT32       Dx,
  IN     INT32       Dy
  )
{
  if (DoomCanWalk (S->Px + Dx, S->Py)) S->Px += Dx;
  if (DoomCanWalk (S->Px, S->Py + Dy)) S->Py += Dy;
}

STATIC EFI_GRAPHICS_OUTPUT_BLT_PIXEL
DoomMakePx (
  IN UINT8 R,
  IN UINT8 G,
  IN UINT8 B
  )
{
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL P;
  P.Blue = B; P.Green = G; P.Red = R; P.Reserved = 0xFF;
  return P;
}

STATIC VOID
DoomPut2x (
  IN EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Fb,
  IN INT32                          X2,
  IN INT32                          Y2,
  IN EFI_GRAPHICS_OUTPUT_BLT_PIXEL  Px
  )
{
  UINT32 R0, R1, C0;
  if (X2 < 0 || X2 >= 320 || Y2 < 0 || Y2 >= 200) return;
  R0 = (UINT32)(Y2 * 2) * DOOM_DISP_W;
  R1 = R0 + DOOM_DISP_W;
  C0 = (UINT32)(X2 * 2);
  Fb[R0 + C0] = Px; Fb[R0 + C0 + 1] = Px;
  Fb[R1 + C0] = Px; Fb[R1 + C0 + 1] = Px;
}

STATIC VOID
DoomDrawControls (
  IN CONST DOOM_STATE  *S
  )
{
  CHAR16 Hud[96];

  FillRect   (18, 64, mScreenW - 36, 98, &C_WHITE);
  BorderRect (18, 64, mScreenW - 36, 98, 2, &C_BORDER);
  FillRect   (18, 64, 10, 49, &C_PINK);
  FillRect   (18, 113, 10, 49, &C_GREEN);
  DrawText   (42, 72, 3, TRUE, &C_TEXT, &C_WHITE, L"AmiaXf DOOM");
  DrawText   (42, 124, 1, FALSE, &C_SUBTEXT, &C_WHITE, L"E1M1: Hangar  |  3D Raycaster Easter Egg on Redmi 8");
  FillRect   (mScreenW - 156, 82, 124, 32, &C_PINK_SOFT);
  BorderRect (mScreenW - 156, 82, 124, 32, 1, &C_PINK);
  DrawTextCentered (mScreenW - 156, 82, 124, 32, 1, TRUE, &C_PINK_DARK, &C_PINK_SOFT, L"E1M1 LIVE");

  FillRect   (26, 172, 668, 424, &C_TEXT);
  BorderRect (26, 172, 668, 424, 3, &C_GREEN);
  FillRect   (26, 172, 668, 8, &C_PINK);

  FillRect   (18, 610, mScreenW - 36, 70, &C_WHITE);
  BorderRect (18, 610, mScreenW - 36, 70, 2, &C_PINK);
  UnicodeSPrint (Hud, sizeof (Hud), L"HP: %3d%%   |   AMMO: %2d   |   KILLS: %d / %d",
    S->Hp, S->Ammo, S->Kills, S->TotalDemons);
  DrawTextCentered (18, 610, mScreenW - 36, 70, 2, TRUE, (S->Hp <= 30) ? &C_DANGER : &C_TEXT, &C_WHITE, Hud);

  FillRect (0, 692, mScreenW, NAV_TOP_Y - 692, &C_BG);

  // LEFT D-PAD (Hold-to-move!)
  FillRect   (120, 728, 120, 114, &C_WHITE); BorderRect (120, 728, 120, 114, 3, &C_GREEN);
  DrawTextCentered (120, 728, 120, 114, 2, TRUE, &C_GREEN_DARK, &C_WHITE, L"FWD");

  FillRect   (18,  856, 120, 114, &C_WHITE); BorderRect (18,  856, 120, 114, 3, &C_PINK);
  DrawTextCentered (18,  856, 120, 114, 2, TRUE, &C_PINK_DARK, &C_WHITE, L"< L");

  FillRect   (222, 856, 120, 114, &C_WHITE); BorderRect (222, 856, 120, 114, 3, &C_PINK);
  DrawTextCentered (222, 856, 120, 114, 2, TRUE, &C_PINK_DARK, &C_WHITE, L"R >");

  FillRect   (120, 984, 120, 114, &C_WHITE); BorderRect (120, 984, 120, 114, 3, &C_GREEN);
  DrawTextCentered (120, 984, 120, 114, 2, TRUE, &C_GREEN_DARK, &C_WHITE, L"BACK");

  // Strafe L / R buttons
  FillRect   (18,  1124, 154, 92, &C_GREEN_SOFT); BorderRect (18,  1124, 154, 92, 2, &C_GREEN);
  DrawTextCentered (18,  1124, 154, 92, 2, TRUE, &C_GREEN_DARK, &C_GREEN_SOFT, L"<< STRF");

  FillRect   (188, 1124, 154, 92, &C_GREEN_SOFT); BorderRect (188, 1124, 154, 92, 2, &C_GREEN);
  DrawTextCentered (188, 1124, 154, 92, 2, TRUE, &C_GREEN_DARK, &C_GREEN_SOFT, L"STRF >>");

  // RIGHT ACTION PAD: Huge FIRE! Button + Toggle Map + Restart
  FillRect   (386, 738, 314, 236, &C_PINK); BorderRect (386, 738, 314, 236, 4, &C_PINK_DARK);
  DrawTextCentered (386, 738, 314, 236, 3, TRUE, &C_WHITE, &C_PINK, L"FIRE !");

  FillRect   (386, 1000, 314, 98, &C_WHITE); BorderRect (386, 1000, 314, 98, 2, &C_GREEN);
  DrawTextCentered (386, 1000, 314, 98, 2, TRUE, &C_GREEN_DARK, &C_WHITE, L"Toggle Map");

  FillRect   (386, 1124, 314, 92, &C_PINK_SOFT); BorderRect (386, 1124, 314, 92, 2, &C_PINK);
  DrawTextCentered (386, 1124, 314, 92, 2, TRUE, &C_PINK_DARK, &C_PINK_SOFT, L"Restart E1M1");

  FillRect   (18, 1252, mScreenW - 36, 56, &C_GREEN_SOFT);
  BorderRect (18, 1252, mScreenW - 36, 56, 1, &C_GREEN);
  DrawTextCentered (18, 1252, mScreenW - 36, 56, 1, TRUE, &C_GREEN_DARK, &C_GREEN_SOFT,
    L"Hold D-Pad to move/turn  |  Eliminate 5 Imps & reach the Green Portal!");

  FillRect (0, NAV_TOP_Y, mScreenW, NAV_HEIGHT, &C_WHITE);
  FillRect (0, NAV_TOP_Y, mScreenW, 2, &C_BORDER);
  FillRect   (18,  NAV_TOP_Y + 18, 214, 72, &C_PINK_SOFT); BorderRect (18, NAV_TOP_Y + 18, 214, 72, 2, &C_PINK);
  DrawTextCentered (18,  NAV_TOP_Y + 18, 214, 72, 2, TRUE, &C_PINK_DARK, &C_PINK_SOFT, L"< Exit");
  FillRect   (253, NAV_TOP_Y + 18, 214, 72, &C_PINK);
  DrawTextCentered (253, NAV_TOP_Y + 18, 214, 72, 2, TRUE, &C_WHITE, &C_PINK, L"Restart");
  FillRect   (488, NAV_TOP_Y + 18, 214, 72, &C_GREEN);
  DrawTextCentered (488, NAV_TOP_Y + 18, 214, 72, 2, TRUE, &C_WHITE, &C_GREEN, S->ShowMap ? L"Map ON" : L"Map OFF");
}

STATIC VOID
DoomUpdateHud (
  IN CONST DOOM_STATE  *S
  )
{
  CHAR16 Hud[96];
  FillRect (20, 612, mScreenW - 40, 66, &C_WHITE);
  if (S->Won) {
    StrCpyS (Hud, ARRAY_SIZE (Hud), L"E1M1 STAGE CLEAR!  Tap Restart or < Exit");
    DrawTextCentered (18, 610, mScreenW - 36, 70, 2, TRUE, &C_GREEN_DARK, &C_WHITE, Hud);
  } else if (S->Dead) {
    StrCpyS (Hud, ARRAY_SIZE (Hud), L"YOU DIED!  Tap Restart E1M1 to try again");
    DrawTextCentered (18, 610, mScreenW - 36, 70, 2, TRUE, &C_DANGER, &C_WHITE, Hud);
  } else {
    UnicodeSPrint (Hud, sizeof (Hud), L"HP: %3d%%   |   AMMO: %2d   |   KILLS: %d / %d",
      S->Hp, S->Ammo, S->Kills, S->TotalDemons);
    DrawTextCentered (18, 610, mScreenW - 36, 70, 2, TRUE, (S->Hp <= 30) ? &C_DANGER : &C_TEXT, &C_WHITE, Hud);
  }
}

STATIC VOID
DoomRenderFrame (
  IN OUT DOOM_STATE                *S,
  IN EFI_GRAPHICS_OUTPUT_BLT_PIXEL *Fb
  )
{
  INT32 ZBuf[DOOM_COLS];
  INT32 Col, y;
  INT32 DirX = DoomCos (S->Ang);
  INT32 DirY = DoomSin (S->Ang);
  INT32 PlnX = -(DirY * 2700) >> 12;
  INT32 PlnY =  (DirX * 2700) >> 12;

  for (Col = 0; Col < DOOM_COLS; Col++) {
    INT32 CamX = ((2 * Col - DOOM_COLS) * 4096) / DOOM_COLS;
    INT32 RayX = DirX + ((PlnX * CamX) >> 12);
    INT32 RayY = DirY + ((PlnY * CamX) >> 12);
    INT32 MapX = S->Px >> 12;
    INT32 MapY = S->Py >> 12;
    INT32 DeltaX = (RayX == 0) ? 0x3FFFFFFF : DoomAbs ((4096 * 4096) / RayX);
    INT32 DeltaY = (RayY == 0) ? 0x3FFFFFFF : DoomAbs ((4096 * 4096) / RayY);
    INT32 StepX, StepY, SideX, SideY;
    INT32 Side = 0, Hit = 0, Steps = 0;
    INT32 PerpDist, LineH, Draw0, Draw1, WallX;

    if (RayX < 0) {
      StepX = -1;
      SideX = (INT32)(((INT64)(S->Px - (MapX << 12)) * DeltaX) >> 12);
    } else {
      StepX = 1;
      SideX = (INT32)(((INT64)(((MapX + 1) << 12) - S->Px) * DeltaX) >> 12);
    }
    if (RayY < 0) {
      StepY = -1;
      SideY = (INT32)(((INT64)(S->Py - (MapY << 12)) * DeltaY) >> 12);
    } else {
      StepY = 1;
      SideY = (INT32)(((INT64)(((MapY + 1) << 12) - S->Py) * DeltaY) >> 12);
    }

    while (Hit == 0 && Steps < 32) {
      if (SideX < SideY) {
        SideX += DeltaX; MapX += StepX; Side = 0;
      } else {
        SideY += DeltaY; MapY += StepY; Side = 1;
      }
      if (MapX < 0 || MapY < 0 || MapX >= DOOM_MAP_SZ || MapY >= DOOM_MAP_SZ) {
        Hit = 1; break;
      }
      Hit = mDoomMap[MapY][MapX];
      Steps++;
    }

    PerpDist = (Side == 0) ? (SideX - DeltaX) : (SideY - DeltaY);
    if (PerpDist < 256) PerpDist = 256;
    ZBuf[Col] = PerpDist;
    if (Col == (DOOM_COLS / 2)) {
      S->CenterWallDist = PerpDist;
    }

    LineH = (DOOM_H * 4096) / PerpDist;
    Draw0 = (DOOM_H - LineH) / 2;
    Draw1 = Draw0 + LineH;

    if (Side == 0) WallX = (S->Py + (INT32)(((INT64)PerpDist * RayY) >> 12)) & 4095;
    else           WallX = (S->Px + (INT32)(((INT64)PerpDist * RayX) >> 12)) & 4095;
    WallX = (WallX >> 8) & 15;

    for (y = 0; y < DOOM_H; y++) {
      EFI_GRAPHICS_OUTPUT_BLT_PIXEL Px;
      if (y < Draw0) {
        UINT8 c = (UINT8)(18 + ((100 - y) / 4));
        Px = DoomMakePx (c, (UINT8)(c + 2), (UINT8)(c + 12));
      } else if (y > Draw1) {
        UINT8 f = (UINT8)(22 + ((y - 100) / 3));
        Px = DoomMakePx (f, (UINT8)(f - 4), (UINT8)(f - 2));
      } else {
        INT32 TexY = ((y - Draw0) * 16) / ((LineH > 0) ? LineH : 1);
        INT32 Shade = 256 - (PerpDist >> 7);
        INT32 R = 140, G = 148, B = 160;
        if (Shade < 55) Shade = 55;
        if (Side == 1) Shade = (Shade * 3) / 4;

        if (Hit == 1) {
          R = 135; G = 145; B = 162;
          if (WallX == 0 || WallX == 15 || TexY == 0 || TexY == 15) { R = 60; G = 68; B = 80; }
          else if (TexY == 8) { R = 95; G = 104; B = 118; }
        } else if (Hit == 2) {
          R = 185; G = 62; B = 68;
          if ((TexY & 3) == 0 || (((WallX + ((TexY & 4) ? 2 : 0)) & 7) == 0)) { R = 85; G = 28; B = 32; }
        } else if (Hit == 3) {
          R = 232; G = 76; B = 152;
          if (TexY == 7 || TexY == 8) { R = 255; G = 175; B = 220; }
          else if (WallX == 0 || WallX == 15) { R = 100; G = 32; B = 70; }
        } else {
          R = 22; G = 205; B = 135;
          if ((TexY ^ WallX) & 2) { R = 14; G = 138; B = 92; }
        }
        R = (R * Shade) >> 8; G = (G * Shade) >> 8; B = (B * Shade) >> 8;
        if (S->HurtFlash > 0) { R = (R + 140 > 255) ? 255 : (R + 140); }
        Px = DoomMakePx ((UINT8)R, (UINT8)G, (UINT8)B);
      }

      DoomPut2x (Fb, Col * 2,     y, Px);
      DoomPut2x (Fb, Col * 2 + 1, y, Px);
    }
  }

  // Project & Draw 3D Sprites sorted far -> near
  {
    INT32 Order[DOOM_MAX_ENT];
    INT64 Dists[DOOM_MAX_ENT];
    INT32 i, j;
    for (i = 0; i < DOOM_MAX_ENT; i++) {
      INT64 dx = S->Ent[i].X - S->Px;
      INT64 dy = S->Ent[i].Y - S->Py;
      Order[i] = i;
      Dists[i] = (dx * dx + dy * dy) >> 12;
    }
    for (i = 0; i < DOOM_MAX_ENT; i++) {
      for (j = i + 1; j < DOOM_MAX_ENT; j++) {
        if (Dists[Order[j]] > Dists[Order[i]]) {
          INT32 T = Order[i]; Order[i] = Order[j]; Order[j] = T;
        }
      }
    }

    for (i = 0; i < DOOM_MAX_ENT; i++) {
      CONST DOOM_ENT *E = &S->Ent[Order[i]];
      INT64 Sx, Sy, Det, TrX, TrY;
      INT32 ScrX, SprH, SprW, Y0, Y1, X0, X1, sc, sy;
      if (!E->Alive) continue;

      Sx  = E->X - S->Px;
      Sy  = E->Y - S->Py;
      Det = ((INT64)PlnX * DirY - (INT64)DirX * PlnY) >> 12;
      if (Det == 0) continue;
      TrX = (( (INT64)DirY * Sx - (INT64)DirX * Sy) / Det);
      TrY = ((-(INT64)PlnY * Sx + (INT64)PlnX * Sy) / Det);
      if (TrY <= 350) continue;

      ScrX = (DOOM_COLS / 2) + (INT32)((TrX * (DOOM_COLS / 2)) / TrY);
      SprH = (INT32)((DOOM_H * 3600LL) / TrY);
      if (SprH > 220) SprH = 220;
      SprW = (SprH * 3) / 4;
      if (SprW < 2) continue;

      Y0 = (DOOM_H - SprH) / 2 + (SprH / 8);
      Y1 = Y0 + SprH;
      X0 = ScrX - SprW / 2;
      X1 = ScrX + SprW / 2;

      for (sc = X0; sc < X1; sc++) {
        INT32 u;
        if (sc < 0 || sc >= DOOM_COLS || TrY >= ZBuf[sc]) continue;
        u = ((sc - X0) * 16) / SprW;
        for (sy = Y0; sy < Y1; sy++) {
          INT32 v;
          BOOLEAN Draw = FALSE;
          EFI_GRAPHICS_OUTPUT_BLT_PIXEL Px = DoomMakePx (255, 255, 255);
          if (sy < 0 || sy >= DOOM_H) continue;
          v = ((sy - Y0) * 16) / SprH;

          if (E->Type == 1) {
            BOOLEAN InHead = (v >= 2 && v <= 6 && u >= 4 && u <= 11);
            BOOLEAN InHorn = (v >= 0 && v <= 2 && (u == 4 || u == 11));
            BOOLEAN InBody = (v >= 7 && v <= 13 && u >= 3 && u <= 12);
            BOOLEAN InLegs = (v >= 14 && v <= 15 && ((u >= 4 && u <= 6) || (u >= 9 && u <= 11)));
            if (InHead || InBody || InLegs || InHorn) {
              Draw = TRUE;
              if (E->HitFlash > 0) Px = DoomMakePx (255, 235, 245);
              else if (InHorn)     Px = DoomMakePx (235, 220, 195);
              else if (v == 4 && (u == 6 || u == 9)) Px = DoomMakePx (50, 255, 110);
              else if (v == 5 && u >= 6 && u <= 9)   Px = DoomMakePx (255, 70, 90);
              else if (InBody && u >= 6 && u <= 9 && v >= 8 && v <= 11) Px = DoomMakePx (195, 52, 85);
              else Px = DoomMakePx (138, 62, 54);
            }
          } else if (E->Type == 2) {
            if (v >= 8 && v <= 15 && u >= 3 && u <= 12) {
              Draw = TRUE;
              if ((u >= 7 && u <= 8 && v >= 10 && v <= 13) || (v == 11 && u >= 5 && u <= 10))
                Px = DoomMakePx (16, 200, 130);
              else
                Px = DoomMakePx (245, 248, 252);
            }
          } else if (E->Type == 3) {
            if (v >= 9 && v <= 15 && u >= 3 && u <= 12) {
              Draw = TRUE;
              Px = (v == 11) ? DoomMakePx (236, 72, 153) : DoomMakePx (235, 185, 55);
            }
          } else if (E->Type == 4) {
            INT32 du = u - 8, dv = v - 8;
            INT32 r2 = du * du + dv * dv;
            if (r2 <= 42) {
              Draw = TRUE;
              if (r2 <= 10) Px = DoomMakePx (255, 255, 255);
              else if (((r2 + (INT32)S->Tick) & 4) != 0) Px = DoomMakePx (236, 72, 153);
              else Px = DoomMakePx (16, 210, 140);
            }
          }

          if (Draw) {
            DoomPut2x (Fb, sc * 2,     sy, Px);
            DoomPut2x (Fb, sc * 2 + 1, sy, Px);
          }
        }
      }
    }
  }

  // Crosshair
  {
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL Ch = DoomMakePx (16, 235, 155);
    INT32 k;
    for (k = -5; k <= 5; k++) {
      if (DoomAbs (k) >= 2) {
        DoomPut2x (Fb, 160 + k, 100, Ch);
        DoomPut2x (Fb, 160, 100 + k, Ch);
      }
    }
  }

  // First-Person Shotgun + Muzzle Flash
  {
    INT32 Recoil = (S->FireTimer > 2) ? 10 : 0;
    INT32 bx, by;
    if (S->FireTimer >= 4) {
      for (by = 124; by < 156; by++) {
        for (bx = 142; bx < 178; bx++) {
          INT32 d = DoomAbs (bx - 160) + DoomAbs (by - 142);
          if (d < 18) {
            DoomPut2x (Fb, bx, by, (d < 8) ? DoomMakePx (255, 255, 210) : DoomMakePx (255, 120, 45));
          }
        }
      }
    }
    for (by = 152 + Recoil; by < 200; by++) {
      for (bx = 148; bx < 172; bx++) {
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL Gun = (bx == 159 || bx == 160) ? DoomMakePx (35, 40, 48)
                                          : ((bx < 153 || bx > 166) ? DoomMakePx (70, 78, 92) : DoomMakePx (125, 136, 152));
        if (by > 180 && (bx < 151 || bx > 168)) Gun = DoomMakePx (236, 72, 153);
        DoomPut2x (Fb, bx, by, Gun);
      }
    }
  }

  // Optional Mini-Map
  if (S->ShowMap) {
    INT32 mx, my, rx, ry;
    for (my = 0; my < DOOM_MAP_SZ; my++) {
      for (mx = 0; mx < DOOM_MAP_SZ; mx++) {
        UINT8 c = mDoomMap[my][mx];
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL Mp = (c == 0) ? DoomMakePx (20, 24, 32)
                                         : ((c == 4) ? DoomMakePx (16, 220, 140)
                                         : ((c == 3) ? DoomMakePx (236, 72, 153) : DoomMakePx (130, 140, 155)));
        for (ry = 0; ry < 3; ry++) {
          for (rx = 0; rx < 3; rx++) {
            DoomPut2x (Fb, 266 + mx * 3 + rx, 6 + my * 3 + ry, Mp);
          }
        }
      }
    }
    for (mx = 0; mx < DOOM_MAX_ENT; mx++) {
      if (S->Ent[mx].Alive && S->Ent[mx].Type == 1) {
        INT32 ex = 266 + (S->Ent[mx].X >> 12) * 3 + 1;
        INT32 ey = 6   + (S->Ent[mx].Y >> 12) * 3 + 1;
        DoomPut2x (Fb, ex, ey, DoomMakePx (255, 60, 60));
      }
    }
    {
      INT32 px = 266 + (S->Px >> 12) * 3 + 1;
      INT32 py = 6   + (S->Py >> 12) * 3 + 1;
      DoomPut2x (Fb, px, py, DoomMakePx (60, 255, 160));
      DoomPut2x (Fb, px + 1, py, DoomMakePx (60, 255, 160));
    }
  }

  mGop->Blt (mGop, Fb, EfiBltBufferToVideo, 0, 0, DOOM_VP_X, DOOM_VP_Y, DOOM_DISP_W, DOOM_DISP_H, DOOM_DISP_W * sizeof (EFI_GRAPHICS_OUTPUT_BLT_PIXEL));
}

STATIC VOID
DoomFireShotgun (
  IN OUT DOOM_STATE  *S
  )
{
  INT32 DirX, DirY, PlnX, PlnY, i;
  INT32 BestIdx = -1;
  INT64 BestDist = 0x7FFFFFFF;

  if (S->Dead || S->Won || S->FireTimer > 0 || S->Ammo <= 0) return;
  S->Ammo--;
  S->FireTimer = 6;

  DirX = DoomCos (S->Ang);
  DirY = DoomSin (S->Ang);
  PlnX = -(DirY * 2700) >> 12;
  PlnY =  (DirX * 2700) >> 12;

  for (i = 0; i < DOOM_MAX_ENT; i++) {
    INT64 Sx, Sy, Det, TrX, TrY;
    INT32 ScrX;
    if (!S->Ent[i].Alive || S->Ent[i].Type != 1) continue;
    Sx  = S->Ent[i].X - S->Px;
    Sy  = S->Ent[i].Y - S->Py;
    Det = ((INT64)PlnX * DirY - (INT64)DirX * PlnY) >> 12;
    if (Det == 0) continue;
    TrX = ( (INT64)DirY * Sx - (INT64)DirX * Sy) / Det;
    TrY = ((-(INT64)PlnY * Sx + (INT64)PlnX * Sy) / Det);
    if (TrY <= 256 || TrY > 8 * 4096) continue;
    if (S->CenterWallDist > 0 && TrY > S->CenterWallDist + 1024) continue;
    ScrX = (DOOM_COLS / 2) + (INT32)((TrX * (DOOM_COLS / 2)) / TrY);
    if (DoomAbs (ScrX - (DOOM_COLS / 2)) <= 22 && TrY < BestDist) {
      BestDist = TrY;
      BestIdx  = i;
    }
  }

  if (BestIdx >= 0) {
    S->Ent[BestIdx].Hp -= 50;
    S->Ent[BestIdx].HitFlash = 4;
    if (S->Ent[BestIdx].Hp <= 0) {
      S->Ent[BestIdx].Alive = FALSE;
      S->Kills++;
    }
  }
}

STATIC VOID
DoomRunEasterEgg (
  VOID
  )
{
  DOOM_STATE                     S;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL  *Fb;
  EFI_EVENT                      FrameTimer = NULL;
  BOOLEAN                        FingerHeld = FALSE;
  UINT32                         HoldX = 0, HoldY = 0;
  BOOLEAN                        TapFired = FALSE;

  Fb = AllocateZeroPool (DOOM_DISP_W * DOOM_DISP_H * sizeof (EFI_GRAPHICS_OUTPUT_BLT_PIXEL));
  if (Fb == NULL) return;

  DoomInitState (&S);
  FillRect (0, STATUS_H, mScreenW, NAV_TOP_Y - STATUS_H, &C_BG);
  RenderStatusBar (FALSE);
  DoomDrawControls (&S);
  DoomRenderFrame (&S, Fb);

  if (EFI_ERROR (gBS->CreateEvent (EVT_TIMER, TPL_CALLBACK, NULL, NULL, &FrameTimer))) {
    FreePool (Fb);
    return;
  }
  gBS->SetTimer (FrameTimer, TimerPeriodic, 400000ULL);

  while (TRUE) {
    UINTN Idx = 0;
    EFI_INPUT_KEY Key;

    gBS->WaitForEvent (1, &FrameTimer, &Idx);
    MmioWrite32 ((UINTN)QCOM_WDT0_RST, 1);
    S.Tick++;
    if ((S.Tick % 25U) == 0) {
      RenderStatusBar (FALSE);
    }

    if (mAbsPtr != NULL) {
      EFI_ABSOLUTE_POINTER_STATE St;
      if (!EFI_ERROR (mAbsPtr->GetState (mAbsPtr, &St))) {
        BOOLEAN Down = ((St.ActiveButtons & EFI_ABSP_TouchActive) != 0);
        if (Down) {
          HoldX = (UINT32)St.CurrentX;
          HoldY = (UINT32)St.CurrentY;
          if (!FingerHeld) TapFired = FALSE;
          FingerHeld = TRUE;
        } else {
          FingerHeld = FALSE;
          TapFired   = FALSE;
        }
      }
    }

    if (gST->ConIn != NULL && !EFI_ERROR (gST->ConIn->ReadKeyStroke (gST->ConIn, &Key))) {
      if (Key.ScanCode == SCAN_ESC) break;
      if (Key.ScanCode == SCAN_UP && !S.Dead && !S.Won) {
        DoomMovePlayer (&S, (DoomCos (S.Ang) * 700) >> 12, (DoomSin (S.Ang) * 700) >> 12);
      } else if (Key.ScanCode == SCAN_DOWN && !S.Dead && !S.Won) {
        S.Ang = (S.Ang + 10) & 255;
      } else if (Key.UnicodeChar == CHAR_CARRIAGE_RETURN) {
        DoomFireShotgun (&S);
      }
    }

    if (FingerHeld) {
      if (HoldY >= NAV_TOP_Y && !TapFired) {
        TapFired = TRUE;
        if (HoldX < 240) {
          break;
        } else if (HoldX < 480) {
          DoomInitState (&S);
          DoomUpdateHud (&S);
        } else {
          S.ShowMap = !S.ShowMap;
          DoomDrawControls (&S);
        }
      } else if (HoldX >= 386 && HoldX <= 700 && HoldY >= 1000 && HoldY <= 1098 && !TapFired) {
        TapFired = TRUE;
        S.ShowMap = !S.ShowMap;
        DoomDrawControls (&S);
      } else if (HoldX >= 386 && HoldX <= 700 && HoldY >= 1124 && HoldY <= 1216 && !TapFired) {
        TapFired = TRUE;
        DoomInitState (&S);
        DoomUpdateHud (&S);
      } else if (!S.Dead && !S.Won) {
        INT32 Spd = 460;
        if (HoldX >= 110 && HoldX <= 250 && HoldY >= 720 && HoldY <= 846) {
          DoomMovePlayer (&S, (DoomCos (S.Ang) * Spd) >> 12, (DoomSin (S.Ang) * Spd) >> 12);
        } else if (HoldX >= 110 && HoldX <= 250 && HoldY >= 980 && HoldY <= 1104) {
          DoomMovePlayer (&S, -(DoomCos (S.Ang) * Spd) >> 12, -(DoomSin (S.Ang) * Spd) >> 12);
        } else if (HoldX >= 10 && HoldX <= 145 && HoldY >= 850 && HoldY <= 976) {
          S.Ang = (S.Ang - 5) & 255;
        } else if (HoldX >= 215 && HoldX <= 350 && HoldY >= 850 && HoldY <= 976) {
          S.Ang = (S.Ang + 5) & 255;
        } else if (HoldX >= 14 && HoldX <= 176 && HoldY >= 1120 && HoldY <= 1220) {
          DoomMovePlayer (&S, (DoomSin (S.Ang) * Spd) >> 12, -(DoomCos (S.Ang) * Spd) >> 12);
        } else if (HoldX >= 184 && HoldX <= 346 && HoldY >= 1120 && HoldY <= 1220) {
          DoomMovePlayer (&S, -(DoomSin (S.Ang) * Spd) >> 12, (DoomCos (S.Ang) * Spd) >> 12);
        } else if (HoldX >= 380 && HoldX <= 704 && HoldY >= 730 && HoldY <= 980) {
          DoomFireShotgun (&S);
        }
      }
    }

    if (S.FireTimer > 0) S.FireTimer--;
    if (S.HurtFlash > 0) S.HurtFlash--;
    if (!S.Dead && !S.Won) {
      INT32 i;
      for (i = 0; i < DOOM_MAX_ENT; i++) {
        INT32 dx, dy, ad;
        if (!S.Ent[i].Alive) continue;
        if (S.Ent[i].HitFlash > 0) S.Ent[i].HitFlash--;
        dx = S.Px - S.Ent[i].X;
        dy = S.Py - S.Ent[i].Y;
        ad = DoomAbs (dx) + DoomAbs (dy);

        if (S.Ent[i].Type == 2 && ad < 2800) {
          S.Ent[i].Alive = FALSE;
          S.Hp += 30; if (S.Hp > 100) S.Hp = 100;
        } else if (S.Ent[i].Type == 3 && ad < 2800) {
          S.Ent[i].Alive = FALSE;
          S.Ammo += 12;
        } else if (S.Ent[i].Type == 4 && ad < 3000) {
          S.Won = TRUE;
        } else if (S.Ent[i].Type == 1) {
          if (ad > 2400 && ad < 28000 && (S.Tick % 2U) == 0) {
            INT32 mx = (dx > 0) ? 140 : ((dx < 0) ? -140 : 0);
            INT32 my = (dy > 0) ? 140 : ((dy < 0) ? -140 : 0);
            if (DoomCanWalk (S.Ent[i].X + mx, S.Ent[i].Y)) S.Ent[i].X += mx;
            if (DoomCanWalk (S.Ent[i].X, S.Ent[i].Y + my)) S.Ent[i].Y += my;
          } else if (ad <= 2600 && (S.Tick % 18U) == 0) {
            S.Hp -= 10;
            S.HurtFlash = 4;
            if (S.Hp <= 0) { S.Hp = 0; S.Dead = TRUE; }
          }
        }
      }
      if (S.Kills >= S.TotalDemons && (S.Px >> 12) >= 13 && (S.Py >> 12) >= 13) {
        S.Won = TRUE;
      }
    }

    DoomRenderFrame (&S, Fb);
    if ((S.Tick % 4U) == 0 || S.FireTimer == 5 || S.HurtFlash == 3 || S.Won || S.Dead) {
      DoomUpdateHud (&S);
    }
  }

  gBS->SetTimer (FrameTimer, TimerCancel, 0);
  gBS->CloseEvent (FrameTimer);
  FreePool (Fb);
}

#endif
