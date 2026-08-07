"""Prosody sweep: synth one line across a param grid"""

from itertools import product

from translate import translate_line
from synth import synth_line

MODES = ["classic-colloquial", "modern-colloquial"]
SPEAKERS = ["priya", "ritu", "shreya", "kavitha"]
TEMPERATURES = [0.6, 0.8]
PACE = 0.9

ENGLISH = "Once upon a time, in a dense forest, there lived a clever fox"


def main() -> None:
    for mode in MODES:
        kannada = translate_line(ENGLISH, mode=mode)
        print(f"[{mode}] {kannada}")
        for speaker, temp in product(SPEAKERS, TEMPERATURES):
            out = f"data/outputs/tuning/{mode}__{speaker}__t{temp}.mp3"
            synth_line(
                kannada, speaker=speaker, out_path=out, temperature=temp, pace=PACE
            )
            print(" Wrote", out)


if __name__ == "__main__":
    main()
