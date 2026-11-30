# GPX Privacy

GPX Privacy is an offline command-line tool and Python library for inspecting GPS tracks and producing a geometry-only copy to share. It works with GPX 1.1 track exports from running, cycling, and mapping apps.

## Quick start

On macOS or Linux, run these commands in Terminal. You'll need Git and Python 3.9 or later. The package has no runtime dependencies.

```sh
git clone https://github.com/vamshikrishnabrungi/gpx-privacy.git
cd gpx-privacy
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

Try the included [synthetic route](examples/sample-activity.gpx). These commands use a fresh temporary directory so you can repeat the demo.

```sh
demo_dir=$(mktemp -d "${TMPDIR:-/tmp}/gpx-demo.XXXXXX")
gpx-privacy inspect examples/sample-activity.gpx
gpx-privacy redact examples/sample-activity.gpx "$demo_dir/to-share.gpx" --radius-m 500
gpx-privacy inspect "$demo_dir/to-share.gpx"
```

You should see **4 points over about 3.34 km** before redaction and **2 points over about 1.11 km** after it. On macOS, run `open -R "$demo_dir/to-share.gpx"` to find the output in Finder.

## Use your own GPX file

Replace `/path/to/activity.gpx` with the path to a GPX track you exported. In macOS Terminal, you can drag the file from Finder after typing `gpx-privacy inspect ` to insert its path.

```sh
gpx-privacy inspect "/path/to/activity.gpx"
gpx-privacy redact "/path/to/activity.gpx" to-share.gpx --radius-m 500
```

`inspect` reports track, segment, and point counts and approximate geodesic distance in meters. It counts only populated tracks and segments. Distances are summed within each recorded segment.

`redact` removes points within the chosen radius of either endpoint, including later passes through those areas. It preserves segment boundaries and breaks output segments where a retained pair might draw a line through a protected area. The output retains latitude and longitude and omits timestamps, names, elevation, waypoints, routes, and extensions. The source file stays intact and the destination must be a new file.

The radius defaults to 500 meters. Review the result on a map before sharing. The visible route and its new endpoints can still reveal approximate locations, especially across repeated activities. Protecting the start and finish also leaves other sensitive places along the route visible.

Redaction accepts one populated track with any number of segments. Export multi-track files as individual activities first. The tool accepts GPX 1.1 files up to 16 MiB and works on track elements (`trk`), not route-only or waypoint-only exports.

## Python API

```python
from pathlib import Path

from gpx_privacy import inspect_gpx, redact_gpx

data = Path("examples/sample-activity.gpx").read_bytes()
summary = inspect_gpx(data)
print(summary.distance_m)

redacted = redact_gpx(data, radius_m=500)
with Path("to-share.gpx").open("xb") as output:
    output.write(redacted)
```

The API raises `GPXError` for unsupported or malformed input, invalid coordinates, and redaction that would leave no usable segment.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

Bug reports are welcome. Use synthetic coordinates when sharing an example.
