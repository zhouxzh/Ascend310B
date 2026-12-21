"""Fresh neural observations can reduce the Nav2 cruise speed.

Physical laser and depth obstacles remain independent of this advisory.
"""
import numpy as np


def person_nearby(result, now, max_age=3.0):
    """Evaluate measured person pixels or new laser person candidates."""
    if not 0 <= now - result['stamp'] <= max_age:
        return False
    model = result.get('model')
    if model in ('esanet', 'emsanet'):
        points = np.asarray(result.get('dynamic_points', ())).reshape(-1, 3)
        # Camera optical coordinates: x is lateral, z is forward.
        near = ((points[:, 2] >= .2) & (points[:, 2] <= 1.5) &
                (np.abs(points[:, 0]) <= .65))
        return np.count_nonzero(near) >= 8
    if model in ('drow3', 'dr-spaam'):
        return any(track['age'] == 0. and track['score'] >= .8 and
                   .2 <= np.linalg.norm(track['position']) <= 1.5
                   for track in result.get('tracks', ()))
    return False


def speed_limit(risk, age, max_age=3.0):
    """Nav2 percentage limit; zero releases this optional restriction."""
    return 75. if risk and 0 <= age <= max_age else 0.
