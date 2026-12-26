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
