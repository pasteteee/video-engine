"""Yarn toys for the story shorts: a toy laid out stitch by stitch from its amikit pattern, drawn and posed.

    render.py  the renderer (numba): soft plied yarn, temporally stable shading
    toy.py     pattern -> yarn centreline per piece, colour per node (colour zones included)
    details.py face, felt, embroidery, appliques (cheeks, motifs) and ribbing
    dance.py   a toy as a posed actor (Dancer) on a Stage

Crocheting on screen (hook, hands, a strand worked into stitches) is a different thing: vengine/crochet.
Needs numba and scipy (requirements-yarn.txt) and the amikit package (folder in $AMIKIT, default /home/user).
"""
