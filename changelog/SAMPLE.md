<!-- generated:begin -->
# Changelog

## [Unreleased]

### Added

- Add coverage of edge-cases for negative values (914a01b)
- Add pr to changelog. (e283178)
- Add test cases to cover corner cases. (6ca1f70)
- Add `context_settings` parameter to `CliRunner.invoke` (#3896) (fdb65f4)
- Add Python 3.15 to the test matrix (#3909) (e57387d)
- Add `context_settings` parameter to `CliRunner.invoke` (90a2973)
- Add Python 3.15 to the test matrix (40134e1)
- Add `Parameter.spec` and deprecate `human_readable_name` (#3877) (2247b35)
- Add `Parameter.spec` and deprecate `human_readable_name` (9f0bcdf)

### Fixed

- Fix typos in organization. (ae6876b)
- Fix inconsistencies in unit test organization. (5c84318)
- Fix name clash after normalization such that name becomes unreachable (7e2545f)

### Changed

- Organize tests 1 (#3942) (fb0a8e1)
- Move test organization to the top. (332e105)
- Move some test out of unit that use a runner. (330a86c)
- Split a large chunk of tests into unit tests following the organization. (e87c8f0)
- Split out more tests into unit tests and other. (c896dfd)
- Move _compat and split_arg_string into unit module. (48f045a)
- Move unit tests into unit folder. Document organization and naming convention. (176827e)
- Parser rewrite followup (#3940) (5e7fe86)
- Merge branch 'main' into parser-rewrite-followup (063c6a5)
- Update the changelog, docs and docstrings for 9.0 (40a26e8)
- Restore `Parameter.human_readable_name`, refs #3877 (ff25307)
- Reject a partial value for an argument after a variadic one (74f0191)
- Accept a non-string value after an optional-value option (b15f282)
- Uncap `flit_core` version requirement (#3936) (433aba8)
- Raise `flit_core` upper bound to `&lt;5` (f3028a5)
- Parser rewrite 2 (#3924) (4f776f2)
- Apply patches, add tests, fix typos to get branch to mergeable state (7a81527)
- Move methods to invocation order. (1ef22c0)
- Factor into _scan_tokens. (0ba0f95)
- Use dataclass for tables. (4e32cda)
- Factor out assign_args. (0fde8db)
- Convert _build_opt_tables to static method. (c12397b)
- Factor build opt tables into method. (e08755d)
- Make parse args private. (733b6f7)
- Unwind factor into own function due to circular imports. (5fa30a1)
- Factor command parser into function. Unwind circular imports a bit. (9016a2b)
- Move parser to _parser. (d77c32b)
- Merge branch 'main' into parser-rewrite-2 (51054b8)
- Upgrade to 3.11 plus. (73686c2)
- Rip out old parser. (50b6889)
- Python 3.11 cleanups (#3921) (08b803c)
- Use `t.Self` and `catch_warnings()` filter arguments (8847720)
- The parameter receives an open file object, not a path (#3918) (8d0cd41)
- Help pages no longer break a line within a hyphenated word (#3902) (a46a95c)
- The parameter receives an open file object, not a path (cad9755)
- Help pages no longer break a line within a hyphenated word (7996a89)
- Rebase changes for parser on main. (af64958)
- Merge stable into main (#3911) (8abb77a)
- Document Click UI scope and direction (#3898) (2e2fcd5)
- Merge stable into main (#3910) (dd149eb)
- Merge branch 'main' into stable (831a687)
- Release 8.5.1 (#3908) (57d9ac6)
- Document Click UI scope and give `click-contrib` its own section (94ad94f)
- Print `\x04` and `\x1a` input bytes as `^D` and `^Z` in `CliRunner` (#3878) (ac0e297)
- Print `\x04` and `\x1a` input bytes as `^D` and `^Z` in `CliRunner` (f8c5a8e)
- Deprecate parameter names that are: not a Python identifier, or a Python Keyword, or not lower-cased (#3866) (06b2a67)
- Deprecate a parameter name that Click 9.0 will refuse or lower case (b90faad)
- Start 8.6.0. (a59f7c6)
- Merge stable into main (#3876) (3cbaa76)
- Stable (#3851) (6aabf09)

### Removed

- Remove runner argument from tests that don't use it. (68e40ed)
- Remove the unused private stream helpers (#3941) (600d772)
- Remove the unused private stream helpers (b084f75)
- Remove deprecations 9.0 (#3929) (656c391)
- Remove more deprecated functionality (b55b5e2)
- Remove BaseCommand, MultiCommand, get_binary_stream, get_text_stream. (4b302e6)
- Remove parser deprecations. Make split_arg_string public. (23c6b93)
- Drop `Sentinel.__copy__` and `__deepcopy__`, test its `object()` values (34e513b)
- Drop support for Python 3.10 (#3920) (e38188e)
- Drop support for Python 3.10 (a2b9b2f)
<!-- generated:end -->
