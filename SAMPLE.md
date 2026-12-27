# Changelog

## Unreleased

Since `v8.1.0`

### Added

- Add the documented `detect` named export (`444974e`)

### Fixed

- Fix the numeric type guards removing `number` from a union in the false branch (`58c629f`)
- Fix `assert.array` throwing for a nested `assert.array` with a message (`4d0c0b4`)
- Fix the narrowed types of several guards and assertions (`7f5cbee`)
- Fix `is.inRange` accepting a value and bounds that are not numbers (`4a8de16`)
- Fix wrong results from `is.class`, `is.directInstanceOf`, `is.htmlElement`, and `is.nodeStream` (`410f25a`)
- Fix `is.blob` rejecting a `File` and `is.error` rejecting a `DOMException` (`9a44b98`)
- Fix the test script on modern Node.js (`2b3255d`)
- Fix CI (`7821031`)

### Changed

- Tweaks (`ebf76d9`)
- Improve tree shaking for named imports (`634ce16`)
- Readme tweaks (`f9a49ec`)
- Meta tweaks (`e9c026c`)

### Removed

_None_
