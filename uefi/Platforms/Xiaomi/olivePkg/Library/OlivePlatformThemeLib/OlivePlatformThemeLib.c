#include <Uefi.h>
#include <Protocol/MsUiThemeProtocol.h>
#include <Library/PlatformThemeLib.h>

#define FILLED_AT_RUNTIME  0

#define FONT_DECL(TABLE, NAME) \
  static MS_UI_FONT_DESCRIPTION TABLE = { \
    MS_UI_CUSTOM_FONT_ ## NAME ## _CELL_HEIGHT, \
    MS_UI_CUSTOM_FONT_ ## NAME ## _CELL_WIDTH, \
    MS_UI_CUSTOM_FONT_ ## NAME ## _MAX_ADVANCE, \
    sizeof (mMsUiFontPackageHdr_ ## NAME), \
    sizeof (mMsUiFontPackageGlyphs_ ## NAME), \
    FILLED_AT_RUNTIME, \
    FILLED_AT_RUNTIME \
  };

#define SCALE  100

#include <Resources/FontPackage_Selawik_Regular_14pt.h>
FONT_DECL (FixedFont, Selawik_Regular_14pt)

#include <Resources/FontPackage_Selawik_Regular_10pt.h>
FONT_DECL (SmallOSKFont, Selawik_Regular_10pt)

FONT_DECL (SmallFont, Selawik_Regular_14pt)

#include <Resources/FontPackage_Selawik_Regular_18pt.h>
FONT_DECL (StandardFont, Selawik_Regular_18pt)

#include <Resources/FontPackage_Selawik_Regular_22pt.h>
FONT_DECL (MediumFont, Selawik_Regular_22pt)

#include <Resources/FontPackage_Selawik_Regular_28pt.h>
FONT_DECL (LargeFont, Selawik_Regular_28pt)

STATIC MS_UI_THEME_DESCRIPTION mOlivePlatformTheme = {
  MS_UI_THEME_PROTOCOL_SIGNATURE,
  MS_UI_THEME_PROTOCOL_VERSION,
  SCALE,
  0,
  FILLED_AT_RUNTIME,
  FILLED_AT_RUNTIME,
  FILLED_AT_RUNTIME,
  FILLED_AT_RUNTIME,
  FILLED_AT_RUNTIME,
  FILLED_AT_RUNTIME
};

MS_UI_THEME_DESCRIPTION *
EFIAPI
PlatformThemeGet (
  VOID
  )
{
  FixedFont.Package    = FONT_PTR_SET &mMsUiFontPackageHdr_Selawik_Regular_14pt;
  FixedFont.Glyphs     = GLYPH_PTR_SET &mMsUiFontPackageGlyphs_Selawik_Regular_14pt;

  SmallOSKFont.Package = FONT_PTR_SET &mMsUiFontPackageHdr_Selawik_Regular_10pt;
  SmallOSKFont.Glyphs  = GLYPH_PTR_SET &mMsUiFontPackageGlyphs_Selawik_Regular_10pt;

  SmallFont.Package    = FONT_PTR_SET &mMsUiFontPackageHdr_Selawik_Regular_14pt;
  SmallFont.Glyphs     = GLYPH_PTR_SET &mMsUiFontPackageGlyphs_Selawik_Regular_14pt;

  StandardFont.Package = FONT_PTR_SET &mMsUiFontPackageHdr_Selawik_Regular_18pt;
  StandardFont.Glyphs  = GLYPH_PTR_SET &mMsUiFontPackageGlyphs_Selawik_Regular_18pt;

  MediumFont.Package   = FONT_PTR_SET &mMsUiFontPackageHdr_Selawik_Regular_22pt;
  MediumFont.Glyphs    = GLYPH_PTR_SET &mMsUiFontPackageGlyphs_Selawik_Regular_22pt;

  LargeFont.Package    = FONT_PTR_SET &mMsUiFontPackageHdr_Selawik_Regular_28pt;
  LargeFont.Glyphs     = GLYPH_PTR_SET &mMsUiFontPackageGlyphs_Selawik_Regular_28pt;

  mOlivePlatformTheme.FixedFont    = FONT_PTR_SET &FixedFont;
  mOlivePlatformTheme.SmallOSKFont = FONT_PTR_SET &SmallOSKFont;
  mOlivePlatformTheme.SmallFont    = FONT_PTR_SET &SmallFont;
  mOlivePlatformTheme.StandardFont = FONT_PTR_SET &StandardFont;
  mOlivePlatformTheme.MediumFont   = FONT_PTR_SET &MediumFont;
  mOlivePlatformTheme.LargeFont    = FONT_PTR_SET &LargeFont;

  return &mOlivePlatformTheme;
}
