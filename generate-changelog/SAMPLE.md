# Changelog

## [Unreleased]

### Added

- Add `context_settings` parameter to `CliRunner.invoke`
- Add Python 3.15 to the test matrix
- Add `Parameter.spec` and deprecate `human_readable_name`

### Changed

- Use `t.Self` and `catch_warnings()` filter arguments
- The parameter receives an open file object, not a path
- Help pages no longer break a line within a hyphenated word
- Document Click UI scope and give `click-contrib` its own section
- Print `\x04` and `\x1a` input bytes as `^D` and `^Z` in `CliRunner`
- Deprecate a parameter name that Click 9.0 will refuse or lower case
- Start 8.6.0.

### Removed

- Drop `Sentinel.__copy__` and `__deepcopy__`, test its `object()` values
- Drop support for Python 3.10

