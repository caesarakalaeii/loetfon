{
  description = "KiCad 10 with its Python module, the KiCad libraries and Freerouting, for pcb/build.sh";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { nixpkgs, ... }:
    let
      pkgs = nixpkgs.legacyPackages.x86_64-linux;
      python = pkgs.python314; # has to match the Python that KiCad was built with
    in
    {
      devShells.x86_64-linux.default = pkgs.mkShellNoCC {
        packages = [
          python
          pkgs.kicad-small
          pkgs.freerouting
        ];
        PYTHONPATH = "${pkgs.kicad-small.base}/${python.sitePackages}";
        PYTHONDONTWRITEBYTECODE = "1";
        KICAD_SYMBOLS = pkgs.kicad.passthru.libraries.symbols;
        KICAD_FOOTPRINTS = pkgs.kicad.passthru.libraries.footprints;
      };
    };
}
