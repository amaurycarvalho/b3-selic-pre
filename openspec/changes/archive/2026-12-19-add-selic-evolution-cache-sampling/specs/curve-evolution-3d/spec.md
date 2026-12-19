# Spec Delta

## MODIFIED Requirements

### Requirement: 3D evolution surface rendering
The system SHALL provide a function `render_3d_evolution(fig, date_rates, consolidated=False)` that renders a 3D surface plot using matplotlib's `plot_surface` with `mpl_toolkits.mplot3d`.

#### Scenario: Basic 3D surface renders without error
- **WHEN** `render_3d_evolution` is called with a valid figure and a dict of `N` date→records entries
- **THEN** the function returns without raising exceptions
- **AND** the figure contains a 3D subplot (`projection='3d'`)

#### Scenario: Surface uses plot_surface
- **WHEN** the 3D evolution chart is rendered
- **THEN** the chart uses `ax.plot_surface()` to draw an interpolated surface connecting adjacent curves

### Requirement: Curves are stacked along Z axis in chronological order
The system SHALL position each of the `N` curves at a distinct Z coordinate, with the most recent date at Z=0 and the oldest date at Z=N-1, preserving chronological order for intermediate layers.

#### Scenario: Z=0 is the most recent date
- **WHEN** the 3D evolution chart is rendered with `N` curves
- **THEN** the most recent curve is positioned at Z=0
- **AND** the oldest curve is positioned at Z=N-1
- **AND** intermediate curves are positioned in chronological order

#### Scenario: Five curves preserve current layer positions
- **WHEN** the 3D evolution chart is rendered with 5 curves
- **THEN** the most recent curve is at Z=0 and the oldest is at Z=4

### Requirement: Individual curves as black lines with decreasing linewidth
The system SHALL overlay each of the `N` curves as a black line on the surface, with linewidth decreasing from the most recent (thickest) to the oldest (thinnest). The five most recent curves SHALL use the existing linewidth ramp; curves older than the fifth most recent SHALL reuse the linewidth of the fifth most recent curve.

#### Scenario: Five black lines overlaid on surface
- **WHEN** the 3D evolution chart is rendered with 5 curves
- **THEN** 5 black lines are plotted on top of the surface, one per curve
- **AND** the most recent curve (Z=0) has the thickest linewidth
- **AND** the oldest curve (Z=4) has the thinnest linewidth
- **AND** intermediate curves have progressively decreasing linewidth

#### Scenario: N black lines overlaid on surface
- **WHEN** the 3D evolution chart is rendered with `N` curves
- **THEN** `N` black lines are plotted on top of the surface, one per curve

#### Scenario: Curves beyond five reuse the fifth linewidth
- **WHEN** the 3D evolution chart is rendered with more than 5 curves
- **THEN** curves older than the fifth most recent use the same linewidth as the fifth most recent curve

### Requirement: Y-axis labels show dates
The system SHALL label the Y (Período) axis ticks with the actual curve labels: ISO dates for sampled cache curves or `Mediana YYYY-MM-DD..YYYY-MM-DD` for synthetic median curves, ordered by layer from most recent/moment 5 to oldest/moment 1.

#### Scenario: Y-axis shows date labels
- **WHEN** the 3D evolution chart is rendered
- **THEN** `ax.set_yticks(z_indices)` is called with the integer Z positions
- **AND** `ax.set_yticklabels(labels, fontsize=8)` shows date labels ordered most-recent-first

#### Scenario: Median curves use period labels
- **WHEN** the 3D evolution chart is rendered with `Mediana`
- **THEN** each Y-axis tick shows the period label `Mediana YYYY-MM-DD..YYYY-MM-DD` for its layer
