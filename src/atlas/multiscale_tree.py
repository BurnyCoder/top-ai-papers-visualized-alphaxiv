"""Draw a radial view of the browser's real tree, independent of the UMAP projection."""
from dataclasses import dataclass
from gzip import decompress
from hashlib import sha256
from math import cos, log, radians, sin, tau
from struct import iter_unpack
from textwrap import fill

from matplotlib.collections import LineCollection
from matplotlib.colors import to_rgb
from matplotlib.patches import Wedge
import numpy as np

from .hierarchy_export import presets


@dataclass(frozen=True)
class TreeView:
    root: int
    children: dict[int, tuple[int, int]]
    fields: dict[int, dict]
    tips: set[int]
    focus: int
    maps: dict[int, np.ndarray]

    @property
    def fields_in_order(self):
        """Return node IDs in palette order, independent of the likes ranking."""
        return _layout(self)[-1]

    @property
    def clockwise(self):
        """Read the chart from the example on the right, independent of browser ranking."""
        groups = self.fields_in_order
        start = groups.index(self.focus)
        return [self.fields[g] for g in groups[start:] + groups[:start]]


def read_tree(folder, study):
    """Expand the released binary merges in reverse until the map's Disciplines preset.

    The stored little-endian pairs are the same ones read by full_web/hierarchy-data.js.
    Checking the compressed bytes against the release avoids mixing two valid trees.
    """
    filename = "upper.bin.gz"
    packed = (folder / filename).read_bytes()
    if sha256(packed).hexdigest() != study.release["files"][filename]:
        raise ValueError("The poster tree does not match the published hierarchy")
    root = 2*study.n-2
    pairs = list(iter_unpack("<II", decompress(packed)))
    levels = {p["name"]: p["k"] for p in presets(1, study.k)}
    limit = levels["Disciplines"]
    if len(pairs) != study.k-1 or limit > study.k:
        raise ValueError("Incomplete upper tree")
    visible = [r for r in study.view["tree"]["rows"] if r["on_map"]]
    fields = {r["node"]: r for r in visible}
    if (len(fields) != len(visible) or any(not r["name"].strip() for r in visible)
            or sum(r["papers"] for r in visible) != study.n):
        raise ValueError("The opening map must name every field and cover every paper")
    frontier = {root}
    children = {}
    for step in range(1, limit):
        parent = root+1-step
        left, right = pairs[-step]
        if parent not in frontier or left == right or max(left, right) >= parent or frontier.intersection((left, right)):
            raise ValueError("Invalid tree split")
        children[parent] = left, right
        frontier.remove(parent)
        frontier.update((left, right))
        if len(frontier) == levels["Fields"] and frontier != fields.keys():
            raise ValueError("The opening groups differ from the map")
    focus = study.view["drill"]["parent"]["node"]
    if focus not in fields or set(children[focus]) != {r["node"] for r in study.view["drill"]["children"]}:
        raise ValueError("The illustrated branch differs from the map")
    with np.load(folder / "field-maps.npz", allow_pickle=False) as archive:
        maps = {int(key): archive[key] for key in archive.files}
    if maps.keys() != fields.keys() or any(
        grid.shape != (192, 192) or grid.dtype != np.dtype("<u4") or grid.sum() != fields[node]["papers"]
        for node, grid in maps.items()
    ):
        raise ValueError("The field maps do not cover the published clusters")
    return TreeView(root, children, fields, frontier, focus, maps)


def _layout(tree):
    """Order tips by descent and keep the worked example on the right of the circle.

    Like a radial dendrogram, every tip lies on one circumference.
    https://d3js.org/d3-hierarchy/cluster
    Radii space successive splits on a log scale. They never use linkage scores.
    """
    order, levels, spans, field = [], {}, {}, {}

    def visit(node, group=None):
        if node in tree.fields:
            group = node
        field[node] = group
        start = len(order)
        if node in tree.tips:
            order.append(node)
            levels[node] = 1.
        else:
            for child in tree.children[node]:
                visit(child, group)
            levels[node] = log(tree.root-node+1, len(tree.tips))
        spans[node] = start, len(order)

    visit(tree.root)
    # A small gap separates opening fields even when a group has just one terminal tip.
    gap = .005
    step = (1-gap*len(tree.fields))/len(order)
    angles, groups = [], []
    for i, leaf in enumerate(order):
        if not groups or groups[-1] != field[leaf]:
            groups.append(field[leaf])
        angles.append(tau*(i*step + len(groups)*gap))
    center = {node: (angles[a]+angles[b-1])/2 for node, (a, b) in spans.items()}
    coords = {node: (center[node]-center[tree.focus], levels[node]) for node in spans}
    return coords, spans, field, groups


# Typography for this release, in the same angular order as the color palettes.
# Each slot gives a horizontal text anchor, alignment and wrap width at radius 200.
# Only the placement is fixed. The merge tree supplies each angle and node ID.
_LABELS = (
    (-238, 57, "right", 12), (-238, -83, "right", 10),
    (-190, -202, "right", 13), (-32, -263, "center", 16),
    (157, -224, "left", 16), (222, -137, "left", 10),
    (241, 0, "left", 10), (180, 185, "left", 16),
    (63, 262, "center", 22), (-170, 223, "right", 16),
)


# Fixed page positions only. Each inset shows the same UMAP coordinate frame.
_CENTERS = ((-181, 47), (-178, -61), (-121, -146), (-26, -188), (84, -165),
            (166, -95), (190, 0), (135, 135), (47, 188), (-116, 150))


def projection_context(tree, background, ink):
    """Use one density scale for the muted catalog behind all fields."""
    base = np.array(to_rgb(background))
    density = np.log1p(sum(tree.maps.values()))
    rgb = base + (np.array(to_rgb(ink))-base) * (.11*(density>0) + .25*density/density.max())[..., None]
    # Leave blank corners transparent so leaders reach the map. Retain all outliers.
    axis = np.linspace(-1, 1, len(density))
    return rgb, (axis[:, None]**2 + axis**2 < .83**2) | (density > 0)


def projection(ax, grid, context, position, width, color, node):
    """Draw occupied bins in color over the entire catalog in muted ink."""
    from scipy.ndimage import maximum_filter

    x, y = position
    half = width / 2
    # Give a rare isolated point a visible marker without inventing papers.
    strength = np.log1p(grid)
    alpha = np.where(grid, .45 + .55 * strength / strength.max(), 0)
    if np.count_nonzero(grid) <= 4:
        # A circular marker at true bin locations keeps a tiny field legible in print.
        yy, xx = np.ogrid[-7:8, -7:8]
        alpha = maximum_filter(alpha, footprint=xx**2 + yy**2 <= 49)
    rgb, visible = context
    image = rgb + (np.array(to_rgb(color)) - rgb) * alpha[..., None]
    image = np.dstack((image, visible | (alpha > 0)))
    # The page y-axis points down. Preserve the stored top-to-bottom row order.
    # https://matplotlib.org/stable/api/_as_gen/matplotlib.axes.Axes.imshow.html
    ax.imshow(image, extent=(x-half, x+half, y+half, y-half), origin="upper", aspect="auto",
              interpolation="hanning", zorder=3, gid=f"map-{node}")


def _label(ax, row, arc, slot, scale, unit, font_size, ink, background, position):
    """Join the middle of a field band to its label, including single-tip fields.

    Offset text and clade bars follow https://yulab-smu.top/treedata-book/chapter5.html
    The figure's y-axis points down, so increasing angles run clockwise.
    """
    dx, dy, align, wrap = slot
    cx, cy = arc.center
    angle = radians((arc.theta1 + arc.theta2)/2)
    radius = arc.r - arc.width/2
    node, color = row["node"], arc.get_facecolor()
    x, y = cx + dx*scale, cy + dy*scale
    start = cx + radius*cos(angle), cy + radius*sin(angle)
    if align == "center":
        end = x, y - np.sign(dy)*31*scale
    else:
        end = x - np.sign(dx)*10*scale, y
    size = scale*unit
    ax.plot(*zip(start, position, end), lw=2.3*size, color=color, solid_capstyle="round", gid=f"leader-{node}")
    ax.scatter(*start, s=(10*size)**2, color=color, edgecolors=background, linewidths=1.6*size, zorder=4)
    label = fill(row["name"], width=wrap, break_long_words=False, break_on_hyphens=False)
    ax.text(x, y, label, fontsize=font_size*size, color=ink, family="DejaVu Sans", weight="bold",
            ha=align, va="center", linespacing=1.09, zorder=5, gid=f"field-{node}")


def draw_tree(ax, tree, cx, cy, radius, unit, colors, trunk, background, *, label_size=19):
    """Draw all forks as smooth radial links with one color per opening field.

    Interpolating angle at increasing radius keeps both children inside the parent's
    angular interval, including very wide splits. https://d3js.org/d3-shape/link
    """
    coords, spans, field, groups = _layout(tree)
    scale = radius/200
    radius = scale*128
    context = projection_context(tree, background, trunk)
    palette = dict(zip(groups, colors, strict=True))
    palette[None] = trunk
    lines, widths, shades = [], [], []
    t = np.linspace(0, 1, 25)
    for parent, kids in tree.children.items():
        a, r = coords[parent]
        # Finish both turns before either child can split. A slow sweep all the
        # way to a late sibling would cut across its earlier sibling's descendants.
        fork = min(coords[node][1] for node in kids)
        for child in kids:
            b, s = coords[child]
            angle = np.r_[a + (b-a)*t*t*(3-2*t), b] if r else b
            distance = radius*np.r_[r+(fork-r)*t, s]
            lines.append(np.column_stack((cx+distance*np.cos(angle), cy+distance*np.sin(angle))))
            start, end = spans[child]
            widths.append(unit * (.8 + .67*(end-start)**.46))
            shades.append(palette[field[child]])
    ax.add_collection(LineCollection(lines, linewidths=widths, colors=shades, capstyle="round", joinstyle="round"))

    def points(nodes, size, edge):
        theta, r = np.array([coords[node] for node in nodes]).T
        ax.scatter(cx+radius*r*np.cos(theta), cy+radius*r*np.sin(theta), s=(size*unit)**2,
                   c=[palette[field[node]] for node in nodes], edgecolors=background,
                   linewidths=edge*unit, zorder=3)

    points(sorted(tree.tips), 1.8, 0)
    points(groups, 11, 1.8)
    points([tree.root], 19, 3)
    # Each outer band groups adjacent displayed tips of the same field.
    # Its span depends on the number of tips, never on a paper or like count.
    half = .95*180 / len(tree.tips)
    for group, slot, (dx, dy) in zip(groups, _LABELS, _CENTERS, strict=True):
        angles = np.degrees([coords[t][0] for t in tree.tips if field[t] == group])
        arc = Wedge((cx, cy), radius*1.061, angles.min()-half, angles.max()+half,
                    width=radius*.032, color=palette[group], lw=0, gid=f"arc-{group}")
        ax.add_patch(arc)
        position = cx + dx*scale, cy + dy*scale
        projection(ax, tree.maps[group], context, position, 78*scale, palette[group], group)
        _label(ax, tree.fields[group], arc, slot, scale, unit, label_size,
               palette[group] if group == tree.focus else trunk, background, position)
    return palette[tree.focus]
