{
  description = "Sona Telegram: Telegram, made for screen readers";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
      package = pkgs.callPackage ./package.nix { src = self; };
    in
    {
      packages.${system}.default = package;

      checks.${system} = {
        # The unit tests run while it is built.
        unit = package;
        # Nixpkgs' TDLib still has every request and answer as they were
        # when this was written (tests/api_check.py).
        api = pkgs.runCommand "sona-telegram-api-test" { nativeBuildInputs = [ pkgs.python3 ]; } ''
          python3 ${./.}/tests/api_check.py ${pkgs.tdlib.src}/td/generate/scheme/td_api.tl
          touch $out
        '';
        # Calls and voice chats, in a network of their own: some of our sound
        # engines, straight and through stand-ins for Telegram's relays and
        # its server; one of them with Chromium, whose WebRTC is the one in
        # Telegram's own programs; and one in the program's window, with a
        # friend at the other side.
        calls = package.overrideAttrs (old: {
          pname = "sona-telegram-calls-test";
          nativeBuildInputs = old.nativeBuildInputs ++ [ pkgs.util-linux pkgs.iproute2 ]
            ++ [ pkgs.xorg-server pkgs.openbox pkgs.dbus pkgs.xdotool package ];
          LIBX11 = "${pkgs.libx11}/lib/libX11.so.6";
          FONTCONFIG_FILE = pkgs.makeFontsConf { fontDirectories = [ pkgs.dejavu_fonts ]; };
          # (Chromium's own closed box does not work inside this one.)
          CHROMIUM_FLAGS = "--no-sandbox --disable-dev-shm-usage";
          checkPhase = ''
            export HOME=$TMPDIR
            unshare --user --map-root-user --net sh -euc '
              ip link set lo up
              ip link add calls type dummy
              ip address add 10.77.0.1/24 dev calls
              ip link set calls up
              python3 -m unittest -v tests/test_callengine.py tests/test_voiceengine.py tests/test_voicestream.py
              python3 tests/browser/call_test.py ${pkgs.chromium}/bin/chromium
              python3 tests/browser/voice_test.py ${pkgs.chromium}/bin/chromium
              ONLY=call_real,voice_real python3 tests/ui_test.py tests/standin_td.py
            '
          '';
          installPhase = "touch $out";
          dontFixup = true;
        });
        # The window, by keyboard, on a hidden display inside the build
        # sandbox, with the stand-in TDLib (tests/ui_test.py says what it
        # keeps apart).
        ui = pkgs.runCommand "sona-telegram-ui-test" {
          nativeBuildInputs = [ pkgs.xorg-server pkgs.openbox pkgs.dbus pkgs.xdotool pkgs.xclip pkgs.python3 package ];
          LIBX11 = "${pkgs.libx11}/lib/libX11.so.6";
          FONTCONFIG_FILE = pkgs.makeFontsConf { fontDirectories = [ pkgs.dejavu_fonts ]; };
        } ''
          export HOME=$TMPDIR
          python3 ${./tests}/ui_test.py ${./tests}/standin_td.py
          touch $out
        '';
      };
    };
}
