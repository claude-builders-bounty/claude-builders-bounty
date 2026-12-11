# Changelog

All notable changes to this project are documented in this file.

<!-- changelog:start -->
## [Unreleased] - 2026-12-11

_Changes since v7.2.0..HEAD (13 commit(s), merge commits excluded)._

### Added

- Add negative assertion helper (2d4956e)
- Add `negativeInteger`, `nonNegativeInteger`, `arrayOf`, and `oneOf` predicates (54fc094)
- Add `finiteNumber`, `nonNegativeNumber`, and `positiveInteger` predicates (63be5c0)

### Fixed

- Fix CI (7821031)
- Fix some type guards (13febb6)
- Fix `isEnumCase` incorrectly accepting numeric enum key names (cb4ee0e)
- Fix `isInRange` silently returning false when range contains `NaN` (ac46b54)
- Fix `isNumericString` incorrectly accepting strings with surrounding whitespace (47415dc)
- Fix handling of functions and arrays in `isEmptyObject` and `isNonEmptyObject` (3b40955)

### Changed

- Meta tweaks (e9c026c)
- 8.1.0 (a439305)
- 8.0.0 (48df5c4)
- Require Node.js 22 (faf7003)

<!-- changelog:end -->
