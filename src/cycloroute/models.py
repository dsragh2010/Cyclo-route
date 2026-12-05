from collections.abc import Callable

Point = tuple[float, float]

Wind = tuple[float, float]

Chunk = dict

ProgressCallback = Callable[[str], None]


Place = dict


LogRow = dict


Totals = dict


AnalysisResult = dict

AlternativeAnalysisResult = dict[str, object]

RankedRouteResult = dict[str, object]
