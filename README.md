# GPX Privacy

GPX Privacy is an offline command-line tool and Python library for inspecting GPS tracks and producing a geometry-only copy to share. It works with GPX 1.1 track exports from running, cycling, and mapping apps.

## Install

Clone this repository and run `python -m pip install .` from its root. GPX Privacy requires Python 3.10 or later and has no runtime dependencies.

## Inspect or redact a track

```sh
gpx-privacy inspect activity.gpx
gpx-privacy redact activity.gpx to-share.gpx --radius-m 500
```

`inspect` reports track, segment, and point counts and approximate geodesic distance in meters. It counts only populated tracks and segments. Distances are summed within each recorded segment.

`redact` removes points within the chosen radius of either endpoint, including later passes through those areas. It preserves segment boundaries and breaks output segments where a retained pair might draw a line through a protected area. The output retains latitude and longitude and omits timestamps, names, elevation, waypoints, routes, and extensions. The source file stays intact and the destination must be a new file.

The radius defaults to 500 meters. Review the result on a map before sharing. The visible route and its new endpoints can still reveal approximate locations, especially across repeated activities. Protecting the start and finish also leaves other sensitive places along the route visible.

Redaction accepts one populated track with any number of segments. Export multi-track files as individual activities first. The tool accepts GPX 1.1 files up to 16 MiB and works on track elements (`trk`), not route-only or waypoint-only exports.

## Python API

```python
from pathlib import Path

from gpx_privacy import inspect_gpx, redact_gpx

data = Path("activity.gpx").read_bytes()
summary = inspect_gpx(data)
print(summary.distance_m)

with Path("to-share.gpx").open("xb") as output:
    output.write(redact_gpx(data, radius_m=500))
```

The API raises `GPXError` for unsupported or malformed input, invalid coordinates, and redaction that would leave no usable segment.

## Development

```sh
python -m pip install -e .
python -m unittest discover -s tests -v
```

Bug reports are welcome. Use synthetic coordinates when sharing an example.
