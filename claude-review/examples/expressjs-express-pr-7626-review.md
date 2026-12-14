## Summary of changes
This PR fixes stale view caching in lib/application.js: changing the 'views', 'view engine' or 'view' setting, or registering a different engine function, now invalidates cached View instances so later renders use the current configuration. Mounted sub-apps also check each cache hit against the inherited default engine and engine function, because changing a parent's settings does not call the child's setters. Seven new tests in test/app.render.js cover directory changes, directory reordering, default-engine and engine replacement, View-constructor replacement, inherited settings and cache reuse when nothing changes.

## Identified risks
- The sub-app cache-hit check in lib/application.js compares only 'view engine' and the engine function; if a parent app changes an inherited 'views' or 'view' setting, the child keeps serving stale cached views that point at the old directory or constructor.
- The sub-app check in render() skips any view that is not an instance of the built-in View, so a custom 'view' constructor used in a mounted app never revalidates when inherited engines change.
- app.set() now replaces this.cache with a new object, while app.engine() deletes keys in place; any code holding a reference to the old app.cache object silently stops seeing cache updates, which is a subtle compatibility change.
- app.set('views', array) clears the whole cache on every call, even when the array is identical, because of the Array.isArray(val) condition; apps that re-set 'views' often (for example per request or in middleware) lose caching entirely.
- Changing 'view engine' clears cached views whose names already include an explicit extension, even though the default engine does not affect them; on large apps with runtime reconfiguration this causes needless re-resolution.
- The engine-replacement branch in app.engine() drops every cached view that is not a built-in View instance, whatever its extension, so apps with a custom View class lose their whole cache on any engine change.
- The 'reordered list' test in test/app.render.js passes only because views.reverse() mutates the same array and Array.isArray forces a clear; it does not show that content-based comparison works, and in-place mutation without a later app.set() call still leaves the cache stale.

## Improvement suggestions
- Extend the sub-app cache-hit validation in app.render to compare the inherited 'views' and 'view' settings as well, for example by storing the root and constructor used to build each cached entry, and add a test that changes parent.set('views', ...) after a child render.
- Clear the cache the same way in app.set and app.engine (either always replace this.cache or always delete keys in place), and document or test the expected behaviour for code that holds an app.cache reference.
- For array values of 'views', compare contents (same length and same elements in order) instead of always invalidating, and add a test that re-setting an equal array keeps the cache.
- Consider keying the cache-hit validation on a single configuration snapshot or version counter stored on the View (views, view engine, View constructor, engine function) instead of spreading invalidation across set(), engine() and render(); this simplifies the logic and covers both mounted and top-level apps the same way.
- Add tests for a custom View constructor in a mounted app, for engine replacement registered without a leading dot (app.engine('tmpl', ...) versus '.tmpl'), and for an engine that View loaded lazily via require() and that is later replaced with app.engine().
- Add a short note to the app.set / app.engine documentation or History.md saying that changing these settings at runtime now invalidates the view cache, because this is a behaviour change.

**Confidence score:** Medium
