# Sona Telegram, for Nix. Sona's team-software/sona-telegram.nix is a copy
# of this file; keep the two the same.
#
# apiFile: a private JSON file with the Telegram API ID and hash
#   {"api_id": 1234567, "api_hash": "0123456789abcdef0123456789abcdef"}
# to build into the package (made at https://my.telegram.org). Left out,
# the program reads ~/.config/sona-telegram/api.json or
# /etc/sona/telegram-api.json instead, and with none of those it fetches
# Sona's shared one from https://sonalinux.com/telegram-api.json once
# and saves it as ~/.config/sona-telegram/api.json. For example:
#   sona-telegram.override { apiFile = /home/me/private/telegram-api.json; }
# The file then sits in the Nix store, which every account on the
# computer can read. That is how every Telegram program ships its ID.
{ lib, stdenvNoCC, makeWrapper, wrapGAppsHook3, gobject-introspection, gtk3
, gsettings-desktop-schemas, adwaita-icon-theme, hicolor-icon-theme
, shared-mime-info, python3, tdlib, gst_all_1, libnice, xdg-utils, speechd
, src, version ? "2.3.0", apiFile ? null }:

let
  python = python3.withPackages (p: [ p.pygobject3 p.pycairo ]);
in
stdenvNoCC.mkDerivation {
  pname = "sona-telegram";
  inherit version src;

  nativeBuildInputs = [ makeWrapper wrapGAppsHook3 gobject-introspection python ];
  # gst-plugins-bad and libnice are for calls.
  buildInputs = [ gtk3 gsettings-desktop-schemas libnice ]
    ++ (with gst_all_1; [ gstreamer gst-plugins-base gst-plugins-good gst-plugins-bad gst-libav ]);
  dontBuild = true;
  dontWrapGApps = true;

  doCheck = true;
  # The stand-in TDLib for the most, and the real one for what it does
  # with no network (td_execute); GStreamer records a test tone.
  checkPhase = ''
    runHook preCheck
    HOME=$TMPDIR SONA_TELEGRAM_TDJSON=${tdlib}/lib/libtdjson.so \
      python3 -m unittest discover -s tests -v
    runHook postCheck
  '';

  installPhase = ''
    runHook preInstall
    mkdir -p $out/share/sona-telegram
    cp -r sona_telegram $out/share/sona-telegram/
    find $out/share/sona-telegram -name __pycache__ -prune -exec rm -rf {} +
    ${lib.optionalString (apiFile != null) ''
      install -Dm644 ${apiFile} $out/share/sona-telegram/sona_telegram/api.json
    ''}
    install -Dm644 data/sona-telegram.desktop $out/share/applications/sona-telegram.desktop
    install -Dm644 data/sona-telegram-autostart.desktop $out/etc/xdg/autostart/sona-telegram.desktop
    install -Dm644 data/sona-telegram.svg $out/share/icons/hicolor/scalable/apps/sona-telegram.svg
    install -Dm644 LICENSE $out/share/licenses/sona-telegram/LICENSE
    install -Dm644 README.md $out/share/doc/sona-telegram/README.md
    runHook postInstall
  '';

  # The last of these: the icons of the buttons, and the list of file
  # types, for a small desktop that has neither.
  postFixup = ''
    makeWrapper ${python}/bin/python3 $out/bin/sona-telegram \
      "''${gappsWrapperArgs[@]}" \
      --add-flags "-m sona_telegram" \
      --prefix PYTHONPATH : "$out/share/sona-telegram" \
      --set-default SONA_TELEGRAM_TDJSON ${tdlib}/lib/libtdjson.so \
      --suffix PATH : ${lib.makeBinPath [ xdg-utils speechd ]} \
      --suffix XDG_DATA_DIRS : ${lib.makeSearchPath "share" [ adwaita-icon-theme hicolor-icon-theme shared-mime-info ]}
  '';

  meta = {
    description = "Telegram, made for screen readers";
    homepage = "https://github.com/sona-linux/sona-telegram";
    license = lib.licenses.gpl3Plus;
    mainProgram = "sona-telegram";
    platforms = lib.platforms.linux;
  };
}
