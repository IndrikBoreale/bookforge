# ruff: noqa: SIM905, E501
"""Compact stop word lists for language detection and frequency analysis."""

DE = frozenset(
    """
aber alle allem allen aller alles als also am an ander andere anderen anderer anderes auch auf aus
bei bin bis bist da damit dann das dass dein deine dem den denn der des dessen dich die dies diese
diesem diesen dieser dieses dir doch dort du durch ein eine einem einen einer eines er es etwas euch
euer für gegen gewesen hab habe haben hat hatte hatten hier hin hinter ich ihm ihn ihnen ihr ihre
ihrem ihren ihrer im in indem ins ist ja jede jedem jeden jeder jedes jetzt kann kein keine keinem
keinen können könnte man manche mein meine mich mir mit muss musste nach nicht nichts noch nun nur ob
oder ohne schon sehr sein seine seinem seinen seiner sich sie sind so solche soll sollte sondern
über um und uns unser unter viel vom von vor war waren warst was weil welche wenn wer werde werden
wie wieder will wir wird wirst wo wollen wollte würde würden zu zum zur zwar zwischen
""".split()
)

EN = frozenset(
    """
a about above after again against all am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has have
having he her here hers herself him himself his how i if in into is it its itself just me more most
my myself no nor not now of off on once only or other our ours ourselves out over own same she should
so some such than that the their theirs them themselves then there these they this those through to
too under until up very was we were what when where which while who whom why will with would you
your yours yourself yourselves
""".split()
)

BY_LANGUAGE = {"de": DE, "en": EN}
