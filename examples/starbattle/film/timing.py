# SPDX-License-Identifier: Apache-2.0
"""Edit the measured Sael take and build chapter, film and subtitle timings."""
from pathlib import Path
import json
import re
import sys

HERE = Path(__file__).resolve().parent
# Each cut is inside a measured pause, followed by cumulative offset in seconds.
EDITS = [(0, .55), (11.64, .96), (16.14, 1.31), (21.08, 1.62), (27.62, 1.98),
         (29.71, 2.43), (36.32, 2.90), (39.29, 3.32), (43.00, 3.89),
         (46.24, 4.25), (47.72, 4.70), (49.34, 5.19), (50.34, 5.95)]
CHAPTERS = [(0, 'Proteus'), (6.00, 'Star Battle'), (12.50, '2,212 guesses'),
            (17.38, 'Trace the wiring'), (22.53, 'The hidden rules'),
            (29.70, 'The only winning board'), (32.03, 'Program Proteus'),
            (39.02, 'Move two stars'), (42.42, 'The copied typo'),
            (46.60, 'Change one bit'), (54.45, 'Restore the bit')]
# Cues in the original voice clock, checked against both the word and
# character alignments. Keep breaths between phrases and the final reveal.
CUES = [
    (.08, 3.24, 'We invented a chip that can\nimpersonate another chip.'),
    (3.41, 5.34, 'It even copied a typo.'),
    (5.68, 8.11, 'Jane Street hid a puzzle in a chip.'),
    (8.19, 10.12, 'You send it a pattern of stars.'),
    (10.2, 11.62, "It tells you if you've won."),
    (11.82, 14.64, 'We tried over two thousand boards.'),
    (14.77, 16.12, 'Not one win.'),
    (16.36, 18.41, 'So our software traced the wiring'),
    (18.43, 21., "in a simulation of Jane Street's chip."),
    (21.16, 25.13, 'Each row, column, and colored region\nneeds two stars.'),
    (25.17, 27.58, "They can't touch, even diagonally."),
    (27.89, 29.68, 'Only one board wins.'),
    (29.91, 32.05, 'We loaded the rules into Proteus.'),
    (32.13, 34.53, 'Now it judges any board on its own,'),
    (34.56, 36.31, 'one square per clock tick.'),
    (36.46, 38.18, 'Move these two stars.'),
    (38.24, 39.28, 'Now they touch.'),
    (39.44, 41.49, 'Both chips send the same hint.'),
    (41.55, 42.99, 'See that quotation mark?'),
    (43.14, 46.23, 'Flip one bit, and Proteus prints a space.'),
    (46.4, 47.71, 'We fixed the typo.'),
    (47.89, 49.33, 'And failed the test.'),
    (49.52, 50.33, 'Put it back.'),
    (50.56, 51.84, 'Perfect match.'),
]


def stamp(t):
    ms = round(1000*t)
    return f'00:{ms//60000:02}:{ms//1000%60:02},{ms%1000:03}'


def words(text):
    plain = text.lower().replace('2,000', 'two thousand').replace('coloured', 'colored')
    return re.sub(r"[^a-z\s]", "", plain).split()


def timing(work):
    def time(t):
        return round(t + next(d for start, d in reversed(EDITS) if start <= t), 3)

    script = (HERE / 'narration.txt').read_text().strip()
    assert ' '.join(script.split()) == ' '.join(' '.join(t.split()) for _, _, t in CUES)
    heard = json.loads((work/'spoken.json').read_text())['text']
    assert words(heard) == words(script)
    cues = [[time(a), time(b), text.replace("'", '’')] for a,b,text in CUES]
    cues[-2][1] = 56.28
    cues[-1][1] = 57.99
    srt = ''
    for i,(a,b,text) in enumerate(cues):
        assert 0 <= a < b <= 60 and (not i or a > cues[i-1][1])
        assert len(text.splitlines()) <= 2 and max(map(len,text.splitlines())) <= 42
        srt += f'{i+1}\n{stamp(a)} --> {stamp(b)}\n{text}\n\n'
    (work/'subtitles.srt').write_text(srt)
    (work/'timing.json').write_text(json.dumps(dict(cues=cues, chapters=CHAPTERS)))
    meta = (';FFMETADATA1\ntitle=Proteus · Star Battle\n'
            'comment=Digital simulation at 100 kHz. English synthetic narration by Sael, '
            'ElevenLabs v4. Original circuit reconstructed by sraghup7.\n')
    for (a,title), (b,_) in zip(CHAPTERS, CHAPTERS[1:] + [(60,'')]):
        meta += f'[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(a*1000)}\nEND={round(b*1000)}\ntitle={title}\n'
    (work/'chapters.txt').write_text(meta)
    print(len(words(script)), 'spoken words,',len(cues),'cues checked against the script.')


if __name__ == '__main__':
    timing(Path(sys.argv[1]))
