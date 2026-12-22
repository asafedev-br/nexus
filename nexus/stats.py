"""Estatística robusta: resiste a picos isolados, que média e desvio padrão não resistem."""

from statistics import median


def baseline(values: list[float], floor: float) -> tuple[float, float]:
    """Centro (mediana) e espalhamento (MAD na escala de um desvio padrão).

    `floor` impede que uma série quase constante trate 0,1 ponto como anomalia.
    """
    center = median(values)
    mad = median(abs(v - center) for v in values)
    return center, max(1.4826 * mad, floor)


def trend(points: list[tuple[float, float]]) -> tuple[float, float]:
    """Inclinação de Theil-Sen e a fração de pares que sobem.

    A inclinação é a mediana das inclinações entre todos os pares de pontos,
    então um salto isolado não a distorce.
    """
    slopes = [
        (v2 - v1) / (t2 - t1)
        for i, (t1, v1) in enumerate(points)
        for t2, v2 in points[i + 1 :]
        if t2 != t1
    ]
    if not slopes:
        return 0.0, 0.0
    return median(slopes), sum(s > 0 for s in slopes) / len(slopes)
