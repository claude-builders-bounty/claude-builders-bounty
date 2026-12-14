## Summary of changes
This pull request makes Express drop cached View objects when the views directory, the default view engine, the View constructor, or a registered engine function changes, so that renders with view cache enabled stop using a stale path or engine. It does this in lib/application.js by clearing the cache in app.set and app.engine, and by checking a mounted sub-app's cached View against the inherited view engine and engine function on each cache hit. Seven new tests in test/app.render.js cover changes to the views directory, the default engine, a replaced engine, a replaced View constructor, inherited settings, directory order, and reuse of the cache when nothing changed.

## Identified risks
- In lib/application.js, app.set replaces this.cache with a new object while app.engine deletes keys from the existing one, so code that holds a reference to app.cache (some apps and test helpers inspect or prime it) silently stops seeing the live cache after app.set('views' | 'view engine' | 'view').
- Because of the Array.isArray(val) condition in app.set, every app.set('views', array) clears the whole cache even when the contents are the same, while changing the same array in place (push, sort or reverse) without calling app.set leaves stale entries; the reorder test only passes because views.reverse() is followed by app.set.
- In app.engine, any cache entry that is not an instance of the built-in View (a custom 'view' constructor) is dropped when any engine is replaced, even an unrelated extension, which can cause unexpected re-lookups for apps that use custom view classes.
- The sub-app check in app.render applies only to instances of the built-in View, so mounted apps that use a custom View constructor still keep stale engines after a parent calls app.engine or changes 'view engine'.
- The sub-app check also reads view.defaultEngine, view.ext and view.engine, which are internal View fields; if View later normalises or lazily resolves the engine differently, the comparison could always fail and the cache would stop working for mounted apps without any visible error.
- Mounted apps now call this.get('view engine') and do a prototype lookup on engines on every cached render, which adds a small cost to the hot path of every sub-app render with caching on.

## Improvement suggestions
- Clear the cache in place in app.set (delete each key, or share one clearViewCache helper with app.engine) instead of assigning a new Object.create(null), so references to app.cache stay valid and both code paths behave the same.
- For array 'views' values, compare the contents element by element against the previous array instead of always invalidating, and document that changing the array in place requires calling app.set again.
- Add a test where a parent app changes 'view engine' or an engine and the child uses a custom View constructor, and decide whether that case should be supported or documented as unsupported.
- Add a test that app.engine() replacing an engine for an unrelated extension keeps cache entries created by a custom View constructor, or narrow the instanceof View fallback so it only drops entries whose ext matches.
- Add a test for a deeper mount chain (grandparent to parent to child) to confirm that the inherited-settings check sees changes made on the grandparent.

**Confidence score:** Medium
