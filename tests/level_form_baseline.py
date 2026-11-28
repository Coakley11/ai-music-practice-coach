"""Known level-trim omissions, as data.  GENERATED - see the guard's docstring.

Each entry is one song that currently loses whole sections at that level.
An entry is a RATCHET, not an approval: it records a defect that exists
today so that NEW omissions fail.  Retire an entry by giving the song
``extensions.full_form_levels`` for that level (or an explicit excerpt
marker) and then deleting its line here - the guard fails if a listed
song no longer omits anything, so a stale entry cannot linger.

``REVIEW`` marks the sections whose loss is still unexplained musically.
``FINAL_CHORUS`` marks the ones where the song stops before its last
chorus, which is the severest shape of this defect.
"""

from __future__ import annotations


# 69 songs drop at least one whole section at Beginner.
BEGINNER_OMISSIONS: dict[str, tuple[str, ...]] = {
    "A Sky Full of Stars|Coldplay": ("Bridge",),
    "Across the Universe|The Beatles": ("Verse 3", "Chorus 3"),  # FINAL CHORUS
    "All You Need Is Love|The Beatles": ("Bridge",),
    "All of Me|John Legend": ("Pre-Chorus 2", "Bridge", "Final Chorus"),  # FINAL CHORUS
    "Am Yisrael Chai|Traditional": ("Refrain",),  # FINAL CHORUS
    "Attention|Charlie Puth": ("Pre-Chorus 2", "Bridge", "Pre-Chorus 3", "Final Chorus"),  # FINAL CHORUS
    "Baby One More Time|Britney Spears": ("Pre-Chorus 2", "Final Chorus"),  # FINAL CHORUS
    "Bad Habits|Ed Sheeran": ("Bridge",),
    "Beat It|Michael Jackson": ("Interlude", "Solo", "Outro Chorus", "Fade Out"),  # FINAL CHORUS
    "Billie Jean|Michael Jackson": ("Bridge", "Chorus (Extension)", "Instrumental"),  # FINAL CHORUS
    "Blue Bossa|Kenny Dorham": ("Head", "Solo"),
    "Breakaway|Kelly Clarkson": ("Instrumental", "Bridge", "Final Chorus", "Outro"),  # FINAL CHORUS
    "California Dreamin'|The Mamas & the Papas": ("Verse 2", "Instrumental", "Verse 3"),
    "Californication|Red Hot Chili Peppers": ("Pre-Chorus", "Guitar Solo"),
    "Careless Whisper|George Michael": ("Bridge",),
    "Castle on the Hill|Ed Sheeran": ("Bridge",),
    "Clocks|Coldplay": ("Bridge", "Solo / Outro Riff"),
    "Complicated|Avril Lavigne": ("Pre-Chorus 2", "Interlude", "Verse 3", "Pre-Chorus 3", "Final Chorus", "Repeat Final Chorus"),  # FINAL CHORUS
    "Daughters|John Mayer": ("Instrumental", "Bridge", "Instrumental Tag", "Interlude", "Final Chorus"),  # FINAL CHORUS
    "Don't Stop Believin'|Journey": ("Interlude 1", "Interlude 2", "Verse 3", "Guitar Solo / Interlude"),
    "Eleanor Rigby|The Beatles": ("Bridge",),
    "Every Breath You Take|The Police": ("Pre-Chorus", "Bridge", "Outro Vamp"),
    "Fix You|Coldplay": ("Bridge (Build)",),
    "Girls Just Want to Have Fun|Cyndi Lauper": ("Bridge",),
    "Gravity|John Mayer": ("Lift / Turnaround", "Solo"),
    "Heal The World|Michael Jackson": ("Pre-Chorus 2", "Bridge", "Chorus 3", "Modulation 1", "Modulation 2", "Final Chorus"),  # FINAL CHORUS
    "Help!|The Beatles": ("Bridge",),
    "Here Comes the Sun|The Beatles": ("Bridge",),
    "Hotel California|Eagles": ("Verse 2A", "Verse 2B", "Verse 3A", "Verse 3B", "Outro Solo"),
    "How Deep Is Your Love|Bee Gees": ("Bridge",),
    "How Far I'll Go|Disney · Moana": ("Pre-Chorus 2", "Key Change", "Final Chorus"),  # FINAL CHORUS
    "I Want It That Way|Backstreet Boys": ("Bridge", "Verse 3", "Pre-Final Chorus", "Key Change", "Final Chorus", "Final Chorus Repeat"),  # FINAL CHORUS
    "I Won't Say (I'm in Love)|Disney · Hercules": ("Pre-Chorus 2", "Ensemble Chorus", "Tag"),  # FINAL CHORUS
    "Imagine|John Lennon": ("Bridge 1", "Bridge 2", "Verse 3", "Bridge 3"),
    "Isn't She Lovely|Stevie Wonder": ("Intro / Harmonica Vamp", "Solo Vamp"),
    "Just the Two of Us|Grover Washington Jr. / Bill Withers": ("Bridge", "Solo"),
    "Just the Way You Are|Billy Joel": ("Bridge", "Refrain 3", "Sax Solo", "Refrain 4", "Outro (Fade)"),  # FINAL CHORUS
    "Let It Be|The Beatles": ("Solo",),
    "Love Story|Taylor Swift": ("Pre-Chorus 2", "Solo", "Bridge", "Final Chorus (Key Change)"),  # FINAL CHORUS
    "Man in the Mirror|Michael Jackson": ("Pre-Chorus 2", "Final Chorus"),  # FINAL CHORUS
    "Marry You|Bruno Mars": ("Bridge 1", "Bridge 2", "Chorus 3", "Middle 8", "Chorus 4"),  # FINAL CHORUS
    "New York State of Mind|Billy Joel": ("Verse 3", "Solo", "Verse 4 (Extended)"),
    "One Note Samba|Antonio Carlos Jobim": ("Ending / Tag",),
    "Oseh Shalom|Traditional": ("Prayer",),
    "Paradise|Coldplay": ("Bridge",),
    "Photograph|Ed Sheeran": ("Pre-Chorus 2", "Bridge", "Chorus 3"),  # FINAL CHORUS
    "Piano Man|Billy Joel": ("Harmonica Intro", "Harmonica Turnaround", "Bridge 1", "Harmonica Section 2", "Verse 3A", "Verse 3B", "Bridge 2", "Verse 4", "Harmonica Section 3", "Verse 5", "Instrumental", "Harmonica Section 4", "Verse 6A", "Verse 6B", "Bridge 3", "Chorus 3", "Final Harmonica Outro"),  # FINAL CHORUS
    "Say|John Mayer": ("Turnaround 1", "Turnaround 2", "Bridge", "Turnaround 3", "Verse 3", "Final Chorus"),  # FINAL CHORUS
    "Scenes from an Italian Restaurant|Billy Joel": ("Outro Vamp",),
    "Shallow|Lady Gaga / Bradley Cooper": ("Bridge", "Gaga build-up"),
    "Slow Dancing in a Burning Room|John Mayer": ("Solo",),
    "Something|The Beatles": ("Bridge (I Don't Want to Leave)", "Guitar Solo (Verse Form)"),
    "Take Me Home, Country Roads|John Denver": ("Bridge",),
    "Take On Me|a-ha": ("Bridge",),
    "Take On Me (MTV Unplugged Version)|a-ha": ("Bridge", "Verse 3", "Final Chorus"),  # FINAL CHORUS
    "The A Team|Ed Sheeran": ("Bridge",),
    "The Scientist|Coldplay": ("N.C. 1", "Instrumental 1", "N.C. 2", "Instrumental 2", "Final Tag"),
    "Thinking Out Loud|Ed Sheeran": ("Turnaround", "Ending Tag", "Pre-Chorus 2", "Instrumental", "Final Chorus"),  # FINAL CHORUS
    "Turn the Lights Back On|Billy Joel": ("Bridge",),
    "Twist and Shout|The Beatles": ("Break",),
    "Uptown Girl|Billy Joel": ("Interlude", "Bridge"),
    "Vienna|Billy Joel": ("Instrumental", "Chorus 3", "Final Chorus"),  # FINAL CHORUS
    "Viva La Vida|Coldplay": ("Interlude", "Interlude 2", "Verse 3", "Bridge / Oh Section", "Final Chorus"),  # FINAL CHORUS
    "Waiting on the World to Change|John Mayer": ("Bridge",),
    "Why Georgia|John Mayer": ("Intro Riff Return", "Verse 2", "Bridge", "Verse 3", "Final Build", "Final Chorus"),  # FINAL CHORUS
    "Wonderwall|Oasis": ("Verse 3", "Bridge 2", "Final Chorus"),  # FINAL CHORUS
    "Yellow|Coldplay": ("Bridge",),
    "You Belong With Me|Taylor Swift": ("Pre-Chorus 2", "Link", "Bridge", "Final Chorus"),  # FINAL CHORUS
    "You've Got a Friend in Me|Randy Newman": ("Bridge", "Final Tag"),
}

# 46 songs drop at least one whole section at Intermediate.
INTERMEDIATE_OMISSIONS: dict[str, tuple[str, ...]] = {
    "Across the Universe|The Beatles": ("Chorus 3",),  # FINAL CHORUS
    "All of Me|John Legend": ("Pre-Chorus 2",),
    "Attention|Charlie Puth": ("Pre-Chorus 2", "Pre-Chorus 3"),
    "Baby One More Time|Britney Spears": ("Pre-Chorus 2",),
    "Beat It|Michael Jackson": ("Interlude", "Solo", "Outro Chorus"),  # FINAL CHORUS
    "Billie Jean|Michael Jackson": ("Instrumental",),
    "Blue Bossa|Kenny Dorham": ("Solo",),
    "Breakaway|Kelly Clarkson": ("Instrumental", "Ending"),
    "California Dreamin'|The Mamas & the Papas": ("Instrumental",),
    "Californication|Red Hot Chili Peppers": ("Guitar Solo",),
    "Clocks|Coldplay": ("Solo / Outro Riff",),
    "Complicated|Avril Lavigne": ("Pre-Chorus 2", "Interlude", "Pre-Chorus 3"),
    "Daughters|John Mayer": ("Instrumental", "Instrumental Tag", "Interlude"),
    "Don't Stop Believin'|Journey": ("Interlude 1", "Interlude 2", "Guitar Solo / Interlude"),
    "Every Breath You Take|The Police": ("Outro Vamp",),
    "Gravity|John Mayer": ("Lift / Turnaround", "Solo"),
    "Heal The World|Michael Jackson": ("Pre-Chorus 2", "Chorus 3"),
    "Hotel California|Eagles": ("Verse 3A", "Verse 3B", "Outro Solo"),
    "How Far I'll Go|Disney · Moana": ("Pre-Chorus 2",),
    "I Won't Say (I'm in Love)|Disney · Hercules": ("Pre-Chorus 2", "Ensemble Chorus", "Tag"),  # FINAL CHORUS
    "Imagine|John Lennon": ("Bridge 2", "Bridge 3"),
    "Isn't She Lovely|Stevie Wonder": ("Intro / Harmonica Vamp", "Solo Vamp"),
    "Just the Two of Us|Grover Washington Jr. / Bill Withers": ("Solo",),
    "Just the Way You Are|Billy Joel": ("Refrain 3", "Sax Solo", "Refrain 4", "Outro"),  # FINAL CHORUS
    "Let It Be|The Beatles": ("Solo",),
    "Love Story|Taylor Swift": ("Pre-Chorus 2", "Solo"),
    "Man in the Mirror|Michael Jackson": ("Pre-Chorus 2",),
    "Marry You|Bruno Mars": ("Bridge 2", "Chorus 3", "Chorus 4"),  # FINAL CHORUS
    "New York State of Mind|Billy Joel": ("Solo",),
    "One Note Samba|Antonio Carlos Jobim": ("Ending / Tag",),
    "Photograph|Ed Sheeran": ("Pre-Chorus 2", "Chorus 3"),  # FINAL CHORUS
    "Piano Man|Billy Joel": ("Harmonica Intro", "Harmonica Turnaround", "Harmonica Section 2", "Bridge 2", "Verse 4", "Harmonica Section 3", "Verse 5", "Instrumental", "Harmonica Section 4", "Verse 6A", "Verse 6B", "Bridge 3", "Chorus 3", "Final Harmonica Outro"),  # FINAL CHORUS
    "Satin Doll|Duke Ellington": ("Turnaround",),
    "Say|John Mayer": ("Turnaround 1", "Turnaround 2", "Turnaround 3"),
    "Scenes from an Italian Restaurant|Billy Joel": ("Outro Vamp",),
    "Slow Dancing in a Burning Room|John Mayer": ("Solo",),
    "Something|The Beatles": ("Guitar Solo (Verse Form)",),
    "The Scientist|Coldplay": ("Instrumental 1", "Instrumental 2", "Final Tag"),
    "Thinking Out Loud|Ed Sheeran": ("Turnaround", "Ending Tag", "Pre-Chorus 2", "Instrumental"),
    "Uptown Girl|Billy Joel": ("Interlude",),
    "Vienna|Billy Joel": ("Instrumental", "Chorus 3"),
    "Viva La Vida|Coldplay": ("Interlude", "Interlude 2"),
    "We Are the Champions|Queen": ("Ending Tag",),
    "Why Georgia|John Mayer": ("Intro Riff Return",),
    "You Belong With Me|Taylor Swift": ("Pre-Chorus 2",),
    "You've Got a Friend in Me|Randy Newman": ("Final Tag",),
}


# Songs that lose their LAST chorus at a level: the guard treats a NEW
# instance of this as a hard failure even if the song is already listed
# above for some other section.
BEGINNER_FINAL_CHORUS_LOSS: frozenset[str] = frozenset({
    "Across the Universe|The Beatles",
    "All of Me|John Legend",
    "Am Yisrael Chai|Traditional",
    "Attention|Charlie Puth",
    "Baby One More Time|Britney Spears",
    "Beat It|Michael Jackson",
    "Billie Jean|Michael Jackson",
    "Breakaway|Kelly Clarkson",
    "Complicated|Avril Lavigne",
    "Daughters|John Mayer",
    "Heal The World|Michael Jackson",
    "How Far I'll Go|Disney · Moana",
    "I Want It That Way|Backstreet Boys",
    "I Won't Say (I'm in Love)|Disney · Hercules",
    "Just the Way You Are|Billy Joel",
    "Love Story|Taylor Swift",
    "Man in the Mirror|Michael Jackson",
    "Marry You|Bruno Mars",
    "Photograph|Ed Sheeran",
    "Piano Man|Billy Joel",
    "Say|John Mayer",
    "Take On Me (MTV Unplugged Version)|a-ha",
    "Thinking Out Loud|Ed Sheeran",
    "Vienna|Billy Joel",
    "Viva La Vida|Coldplay",
    "Why Georgia|John Mayer",
    "Wonderwall|Oasis",
    "You Belong With Me|Taylor Swift",
})

INTERMEDIATE_FINAL_CHORUS_LOSS: frozenset[str] = frozenset({
    "Across the Universe|The Beatles",
    "Beat It|Michael Jackson",
    "I Won't Say (I'm in Love)|Disney · Hercules",
    "Just the Way You Are|Billy Joel",
    "Marry You|Bruno Mars",
    "Photograph|Ed Sheeran",
    "Piano Man|Billy Joel",
})

