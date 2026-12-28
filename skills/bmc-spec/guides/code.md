# Reading source code: OpenBMC, Aspeed and Nuvoton repositories

## Code workflow (OpenBMC questions)

1. Pick the repository: `repos --topic T` (ipmi, redfish, pldm, sensors,
   power, state, firmware-update, oem, openpower, ...). When no topic fits,
   `repos --search PATTERN` asks GitHub; when `gh` is not there, say which
   repository you guessed and why. Any repository of the openbmc
   organisation can be cloned by name even when the catalog does not list
   it; the `note:` line tells you it was a guess, and so should your answer.
   Kernel questions (hwmon sysfs attributes, I2C, GPIO, PECI, the IPMI
   and MCTP drivers, NC-SI) go to the `linux` Code Tree (topics `kernel`,
   `hwmon`, `ipmi`, `mctp`, ...), which holds `Documentation/` and the
   BMC-facing driver directories only; PECI in particular has no open
   specification, the driver and `Documentation/` are the reference.
   For another directory add `--path DIR` to the `clone`; when `code` says
   a file is not checked out, run the command it prints. An upstream kernel
   version (`v7.3.4`) is a tag of `linux-stable`, not of `linux`. Which
   kernel an OpenBMC release builds for a platform: `repos --kernels
   --release L`.
   Libraries OpenBMC fetches from other projects are catalog trees too,
   pinned by `--release` like the rest: `libspdm`, `spdm-emu` (SPDM),
   `mctp` (the mctp tool and mctpd), `nvme-cli`, `libnvme`, the IPMI
   command line tool (`repos --topic ipmi`), `i2c-tools`, `ethtool`,
   `tpm2-tss` and `tpm2-tools`. The last four are built from release
   tarballs: `--release` checks out the tag the recipe's version names
   (the `pin:` line says which), the tag's source, not the tarball.
   A question that names a SoC vendor (Aspeed, Nuvoton), a SoC (AST2600,
   AST2700, NPCM7XX, NPCM8XX) or a vendor SDK version goes to that
   vendor's tree first (`repos --topic aspeed`, `--topic ast2600`, ...:
   `aspeed-linux`, `aspeed-u-boot`, `aspeed-openbmc`, `nuvoton-linux`,
   ...); anything else goes upstream first. When you read both and they
   differ (a driver only the vendor carries, another compatible string, a
   different register sequence), say how; one side alone is not a
   comparison. Only the catalog's vendor trees can be cloned; an unlisted
   `aspeed-*` or `nuvoton-*` id is refused, not guessed.
2. Pick the commit. The user names a release ("we ship 2.18.0", "our base
   is scarthgap"): `clone REPO --release L`. A branch, tag or commit of the
   repository itself: `clone REPO --ref R`. Nothing named: `clone REPO`
   (default branch), unless `config.toml` sets a default Release, which
   `clone` and the reading commands then use and announce. A vendor tree
   has no Release: it is held at the vendor's default branch (its newest
   SDK branch), another SDK branch is `--ref`, `--release` exits 2 and the
   configured Release is skipped with a `note:`. A library the Release
   does not ship (`no recipe in this release names spdm-emu`) is read at
   `--ref` (its default branch or a tag), and the answer says the Release
   does not carry it. Name the tree's branch and date in the answer, as
   the `cite:` line gives them. Never edit
   `config.toml` yourself; a newer release is the user's move. `check`
   (no document) says when `openbmc/openbmc` has a tag newer than the
   configured release; mention it, do not act on it.
3. `grep REPO PATTERN` for the identifier, D-Bus interface, command name
   or Redfish property; `--context 2` to see the surrounding lines;
   `--glob 'src/*.cpp'` to narrow.
4. `code REPO PATH --lines A-B` for the lines you will cite; keep ranges
   small (a function, not a file).
5. Answer with a Citation per claim. A `note:` line saying a user checkout
   was used means the answer is about the user's own working tree: say so.

## Commands

| Command | What it does |
|---|---|
| `repos [--topic T]` | the catalog's repositories, one per line, four tab-separated fields: id, held Code Trees (`commit7 provenance`, then `(also NAME, ...)` for the other names a tree answers, `superseded` when re-fetched) or `-`, `user checkout: path` or `-`, topics; a first line `release: L (config.toml) -> openbmc <commit7>` when a default Release is set. Vendor trees are the ids starting `aspeed-` or `nuvoton-` (their topics carry the vendor and SoC names); they are the only vendor repositories `clone` accepts |
| `repos --kernels [--release L]` | the kernel each platform layer of an OpenBMC release builds (the `config.toml` default Release without `--release`; exit 2 with neither). A `release: L -> openbmc <commit7>` line, then one line per kernel recipe, five tab-separated fields: recipe path, repository id (or `URL (not in catalog)`), branch, full commit, `LINUX_VERSION`; `-` for what the recipe does not set. Fetches the recipes of the `openbmc` repository only, no kernel. Recipes that name their kernel without the `KSRC` variable (Raspberry Pi, `linux-yocto`) are not listed |
| `repos --search PATTERN` | GitHub code search over the openbmc organisation through `gh` (must be installed and logged in), `repo path` per hit; searches default branches only. For when no topic matches |
| `clone REPO [--ref R \| --release L] [--path P]... [--force]` | bring the repository into the Library as a Code Tree (REPO not in the catalog: `https://github.com/openbmc/REPO.git` is tried, with a `note:` saying so, and `repos` lists it as `(not in catalog)` afterwards; an unlisted `aspeed-*` or `nuvoton-*` id exits 2 instead): at branch/tag/full commit R, at the Pin of OpenBMC release L (not for a vendor tree: exit 2) (the `openbmc` repository is fetched at L first, recipes only), or at the default branch. Prints `cloned <repo> <commit7> (<provenance>) -> <path>` or `held ...` when the commit was already in the Library (nothing downloaded; `--force` still asks the remote where the name points); `--force` resolves a moving name again and prints `superseded` for the older tree of that branch, whether it was held under `--ref` or as the default branch; a plain clone also marks superseded a default-branch tree another branch left (a changed catalog `ref`). A plain clone that lands on a commit held under `--ref` or `--release` keeps that tree, prints `held` with its own provenance (`held ... (release L)`), and marks it the default-branch tree: the next plain clone, and `grep` / `code` without `--ref`, use it until a plain clone resolves elsewhere. A `--ref` or `--release` clone that lands on a commit held under another name records that name on the tree (`also`): it prints `held` with the tree's own provenance, `grep` / `code` with that `--ref` or `--release` read the tree and cite it under the name asked, and the tree is superseded only when none of its names is left. Uses the `config.toml` default Release when no flag is given, and says `release: L (from config.toml)`. `--path P` (repeatable) also checks out directory P, or the directory of file P, in the tree it reaches, held or new: `note: <repo> <commit7> now also holds P`; the tree keeps it, a tree of another commit does not have it. A path the commit lacks exits 2 and changes nothing (`P is not in <repo> <commit7>`), so does any path for a repository held by file patterns (`openbmc`). `note: linux-aspeed decides the commit of linux; left out: <recipe> pins <commit12>` means the release's platforms build different kernels and the tree is the Aspeed and Nuvoton one: say so when the question is about another platform |
| `grep REPO PATTERN [--ref R \| --release L] [--regex] [-i] [--glob G] [--context N] [--max N]` | `git grep` over the selected Code Tree (user checkout first, then the named Ref or Release, then the config Release, then a held tree of the branch the catalog `ref` names, then the default-branch tree): one hit per line `REPO@commit7 path:line \| text`, context lines as `line N:` with `--` between groups, at most 50 hits unless `--max` (0 = all); `no hits`; exit 2 with the `clone` command when the tree is not held. Case-sensitive unless `-i` (`--ignore-case`), a fixed string unless `--regex` |
| `code REPO PATH [--lines A-B] [--ref R \| --release L]` | a `cite:` line then the file's lines behind their numbers; a file over 200 lines needs `--lines`. Same tree selection as `grep`; a `note:` line says when a user checkout or the config Release was used. For a file the commit has outside the directories held, exit 2 with the `clone ... --path` command that fetches it |

## Rules

- `clone` is one repository at a time (2 to 32 MB each, a kernel 100 to
  140); a Release needs
  the `openbmc` repository too (the recipe files of every layer, about 28
  MB), so `--release` resolves any repository a layer's recipe pins; a
  repository no layer builds has no Pin and `clone` says so. For the
  `openbmc` repository itself a release is its tag or branch: `clone openbmc
  --release L` and `grep openbmc ... --release L` read the recipes at L.
  Repository ids are case-insensitive; a commit given to `--ref` must be
  the full 40 characters.

## Vocabulary

- **Code Tree**: a shallow checkout of one catalog repository at one
  commit, at `code/<repo>/<commit>/` in the Library. The commit is its
  identity; the Ref or Release it was reached by is its provenance.
  Several Code Trees of one repository coexist (master today, the one a
  product ships); a re-fetched moving name marks the older tree
  `superseded`, never deletes it.
- **Ref**: a name on the component repository itself: a branch, a tag or
  a full commit id. Without one, the repository's default branch at fetch
  time (`master` for most OpenBMC repositories, `main` for libpldm). A
  library from another project has its own project's default (`main` for
  libspdm).
- **Release**: a tag (`2.18.0`) or a Yocto-named branch (`scarthgap`) of
  `openbmc/openbmc`, whose recipes fix which commit of every component
  ships together. `config.toml` at the Library root may set a default
  Release for every answer; the tool never changes it.
- **Pin**: the commit of a component repository that a Release fixes
  through its recipe (`SRCREV`). `clone REPO --release L` resolves the Pin
  and holds the Code Tree at that commit.
- **User checkout**: a local checkout the user names in `config.toml`
  (`[code.checkouts] bmcweb = "/path"`); it wins over every Library Code
  Tree of that repository, whatever it has checked out.
