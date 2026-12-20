# Changelog

## [8.5.1-51-g656c391] - 2026-12-20

### Added
- Add pr to changelog.
- Add test cases to cover corner cases.
- Add `context_settings` parameter to `CliRunner.invoke`
- Add Python 3.15 to the test matrix
- Add `Parameter.spec` and deprecate `human_readable_name`

### Fixed
- Fix name clash after normalization such that name becomes unreachable

### Changed
- Apply patches, add tests, fix typos to get branch to mergeable state
- Move methods to invocation order.
- Factor into _scan_tokens.
- Use dataclass for tables.
- Factor out assign_args.
- Convert _build_opt_tables to static method.
- Factor build opt tables into method.
- Make parse args private.
- Unwind factor into own function due to circular imports.
- Factor command parser into function. Unwind circular imports a bit.
- Move parser to _parser.
- Upgrade to 3.11 plus.
- Rip out old parser.
- Use `t.Self` and `catch_warnings()` filter arguments
- The parameter receives an open file object, not a path
- Help pages no longer break a line within a hyphenated word
- Rebase changes for parser on main.
- Document Click UI scope and give `click-contrib` its own section
- Print `\x04` and `\x1a` input bytes as `^D` and `^Z` in `CliRunner`
- Deprecate a parameter name that Click 9.0 will refuse or lower case

### Removed
- Remove more deprecated functionality
- Remove BaseCommand, MultiCommand, get_binary_stream, get_text_stream.
- Remove parser deprecations. Make split_arg_string public.
- Drop `Sentinel.__copy__` and `__deepcopy__`, test its `object()` values
- Drop support for Python 3.10

