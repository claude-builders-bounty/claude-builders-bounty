# Changelog

<!-- changelog-generator:start -->
## [Unreleased]

### Added
- Add pr to changelog. (`e283178`)
- Add test cases to cover corner cases. (`6ca1f70`)
- Add \`context\_settings\` parameter to \`CliRunner.invoke\` (`90a2973`)
- Add Python 3.15 to the test matrix (`40134e1`)
- Add \`Parameter.spec\` and deprecate \`human\_readable\_name\` (`9f0bcdf`)

### Fixed
- Fix name clash after normalization such that name becomes unreachable (`7e2545f`)

### Changed
- Apply patches, add tests, fix typos to get branch to mergeable state (`7a81527`)
- Move methods to invocation order. (`1ef22c0`)
- Factor into \_scan\_tokens. (`0ba0f95`)
- Use dataclass for tables. (`4e32cda`)
- Factor out assign\_args. (`0fde8db`)
- Convert \_build\_opt\_tables to static method. (`c12397b`)
- Factor build opt tables into method. (`e08755d`)
- Make parse args private. (`733b6f7`)
- Unwind factor into own function due to circular imports. (`5fa30a1`)
- Factor command parser into function. Unwind circular imports a bit. (`9016a2b`)
- Move parser to \_parser. (`d77c32b`)
- Upgrade to 3.11 plus. (`73686c2`)
- Rip out old parser. (`50b6889`)
- Use \`t.Self\` and \`catch\_warnings()\` filter arguments (`8847720`)
- The parameter receives an open file object, not a path (`cad9755`)
- Help pages no longer break a line within a hyphenated word (`7996a89`)
- Rebase changes for parser on main. (`af64958`)
- Document Click UI scope and give \`click-contrib\` its own section (`94ad94f`)
- Print \`\\x04\` and \`\\x1a\` input bytes as \`^D\` and \`^Z\` in \`CliRunner\` (`f8c5a8e`)
- Deprecate a parameter name that Click 9.0 will refuse or lower case (`b90faad`)
- Start 8.6.0. (`a59f7c6`)

### Removed
- Remove more deprecated functionality (`b55b5e2`)
- Remove BaseCommand, MultiCommand, get\_binary\_stream, get\_text\_stream. (`4b302e6`)
- Remove parser deprecations. Make split\_arg\_string public. (`23c6b93`)
- Drop \`Sentinel.\_\_copy\_\_\` and \`\_\_deepcopy\_\_\`, test its \`object()\` values (`34e513b`)
- Drop support for Python 3.10 (`a2b9b2f`)

<!-- changelog-generator:end -->
