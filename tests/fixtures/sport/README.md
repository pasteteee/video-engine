Draft sport episodes made by sport-video-engine from its synthetic fixture (`fixtures/synthetic_football_20s`):

    python -m sengine story draft fixtures/synthetic_football_20s --preset sport_T1 --out decoy_run \
        --chapters b02,b03,b01 --headline m_peak_speed_rb --angle "The goal was made by a run nobody passed to."
    python -m sengine story draft fixtures/synthetic_football_20s --preset sport_T1 --out the_finish \
        --chapters b01,b04 --order reverse --no-context --seed 1 --headline m_shot_speed
    python -m sengine story draft fixtures/synthetic_football_20s --preset sport_T8 --out top_speed_short --chapters b03

The data bundle itself (`02_research/bundles/`) is left out; `vengine validate` warns that it is missing. The
overlay plans are checked by sport-video-engine's tests, where the bundle lives.
