"""Reaction Compilation: a bank of TikTok / Instagram clips about money pain (rent, layoffs, retirement...),
transcribed and tagged by topic, with each clip's strongest 8-25 s marked, for the Reaction Compilation video style.

    python -m reaction.bank pull --niche housing        # newest videos of every creator in that niche
    python -m reaction.bank add-links links.txt --niche work_money
    python -m reaction.bank process                     # transcribe + tag + peaks for anything new
    python -m reaction.bank find "section 8 terminated" -n 20
    python -m reaction.seed https://www.youtube.com/watch?v=RrgyoPvO7w4 --niche housing
"""
