# Plotly non-geo distributions

The application source uses scatter, bar, box, pie, heatmap, contour,
surface, scatter3d and waterfall. No geo/map trace or map layout is present.
Neither Cartesian alone nor gl3d alone supports all these trace families.

Keep Plotly at 3.6.0 and load three independent distributions lazily through
react-plotly.js/factory: Cartesian (default), gl3d (3D traces), finance (waterfall).
The plotly.js npm name aliases plotly.js-cartesian-dist-min so the React peer
dependency does not reinstall the full Plotly source and unused MapLibre tree.

Fresh npm ci: no maplibre-gl/mapbox-gl dependency; audit has 0 critical, 7 high,
6 moderate findings. This is not a clean-audit claim. No Next/React versions change.
TypeScript passed; existing 405 frontend tests passed before the bundle guards.

Visual check: standalone installed 3.6.0 distributions rendered all nine used
trace families in headless Chrome with SwiftShader, zero page errors. Inspected
screenshots for six Cartesian charts, surface/scatter3d, and waterfall. This proves
bundle trace support, not every application page or interaction. CI must still
prove the Next build and app smoke tests; no production deployment was made.

Reference: https://github.com/plotly/plotly.js/blob/master/dist/README.md

Future plots mixing 3D with non-scatter Cartesian traces need an explicit bundle
strategy; this router covers the current chart combinations, not arbitrary Plotly.
