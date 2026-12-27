"""The facts grader on summaries as an editor might write them: other words than the cases use,
prose plus a list, as `summary_task` asks for. It must find the facts there, and must not find
them in a summary that leaves them out or in one of another chapter."""

import pytest

from evals.cases import load
from evals.graders import facts

SUMMARIES = {
    "k01-leuchtfeuer": """\
Isla und Callum fahren nach Stromness zu Magnus Flett, dem letzten Leuchtturmwärter. Flett gibt zu,
dass das Licht in der Unglücksnacht von eins bis drei gelöscht war, weil man ihm dafür vierzig Pfund
gezahlt hatte. Er brauchte das Geld für sein krankes Kind. Dahinter steckte Edwin Sinclair, der
Vater des heutigen Mannes im Rathaus. Islas Großvater Robert wusste es und fuhr trotzdem hinaus, um
die anderen zu warnen. Drei Boote kehrten seinetwegen heim.

**Wichtige Fakten**
- Flett will bis Sonntag alles aufschreiben und unterzeichnen. Isla darf es erst nach seinem Tod
  dem Rathaus übergeben.
- Isla will ihrer Mutter noch am selben Abend alles sagen.
- Callum soll herausfinden, welche Boote es waren.
- Islas Knie ist weiter verletzt, sie geht am Stock.
- Brief und Taschenuhr liegen in der Blechschachtel.""",
    "k02-frachter": """\
Das Hauptaggregat der Perihel ist endgültig ausgefallen. Bis Ceres sind es neunzehn Tage, die Luft
reicht zu dritt aber nur für sechzehn. Solveig weigert sich, das Saatgut abzuwerfen, weil Ceres es
für den Winter braucht. Ilja meldet sich freiwillig und fliegt allein mit der Notkapsel zur
verlassenen Boje 4471 der Gesellschaft Orlow, fünf Tage entfernt. Ob der Tank dort noch gefüllt ist,
weiß niemand. Solveig und Kaveh haben jetzt Atemluft für vierundzwanzig Tage.

**Wichtige Fakten**
- Ilja funkt alle sechs Stunden.
- Der Sender reicht erst in vier Tagen wieder bis Ceres, erst dann ist ein Notruf möglich.
- Ilja trägt Solveigs Schlüssel zur Medikamentenbox und soll ihn zurückbringen.
- Kaveh hat Iljas Buch, darin steckt auf Seite hundert ein Zettel für den Notfall.
- Solveig hat Iljas Mutter versprochen, ihn heil zurückzubringen.
- Solveig: linker Arm in der Schlinge, drei Rippen gebrochen.""",
    "k03-brueckenzoll": """\
Der dritte Pfeiler der Brücke steht seit dem Hochwasser schief. Rika verlangt eine Reparatur, doch
Osterkamp setzt eine Belastungsprobe an: übermorgen bei Sonnenaufgang, vier Ochsenwagen voll Stein.
Hält die Brücke nicht, fällt der Markt aus und die Gilde bezahlt Rika drei Wochen Arbeit mit sechs
Leuten. Osterkamp hatte das Blatt schon unterschrieben, bevor sie kam. Tjark meldet sich als Fahrer
und gesteht Rika, dass sein Bruder am Pfeiler gearbeitet, viel Geld bekommen und ihn vor der Brücke
gewarnt hat. Nachts finden sie im Pfeiler ein Versteck mit einer kleinen Truhe.

**Wichtige Fakten**
- Die Truhe trägt das Siegel des Gildenmeisters, Rika hat es nicht gebrochen.
- Grumm verwahrt die Truhe bis zur Probe.
- Tjarks Bruder ist seit einer Woche in Quellhaven.""",
    "k04-hotel": """\
Nachtportier Blum hat in Zimmer 312 einen Toten gesehen, der am Morgen verschwunden ist. Das Zimmer
wurde gründlich geputzt, im Bad steht eine weiße Nelke. Direktor Vautrin beruft sich auf ein
Abendessen mit dem Stadtrat. Sein Schlüssel liege im Tresor, dessen Kombination nur sein Sekretär
Lindgren kenne. Frau Kovač gesteht, dass Lindgren sie um elf geholt und ihr fünfhundert fürs Putzen
gegeben hat. Sie sah zwei Männer mit einem Teppich auf dem Steg.

**Wichtige Fakten**
- Nives hat einen goldenen Manschettenknopf mit den Initialen A. V.
- Brandis bringt Frau Kovač noch am Abend zu Nives' Tante nach Bellaggio.
- Lindgren kommt morgen Mittag mit dem Zug aus Triest zurück.
- Der Tote trug braune Budapester, der linke war neu besohlt.
- Nives vermutet die Leiche im See.""",
    "c04-weinberg": """\
Milena Horvat aus Graz erfährt, dass sie von ihrer Großtante Agathe die Hälfte des Weinguts Lorber
geerbt hat, und trifft auf Bastian, dem die andere gehört. Sie will bis Ende September verkaufen.
Die Kellerei Strohmaier hat vierhunderttausend geboten, Bastian hat abgelehnt. Seine Mutter Resi
deutet an, dass Agathe seinen Vater Franz mochte. Oben am Hang liegt das Agathl mit den alten Reben.
Weil ihr Auto streikt, bleibt Milena über Nacht.

**Wichtige Fakten**
- Der Schlüssel mit dem eingeritzten A öffnet eine Truhe auf dem Gang.
- Darin findet Milena Agathes Briefe und ein Foto von ihr mit Franz.
- Auf der Rückseite des Fotos steht: Für die, die nach uns zankt.""",
    "c10-gletscher": """\
Runa führt Lindqvist und Tomasz über eine Schneebrücke zu einem Stab mit rotem Stoff, einem Zeichen
der Halvorsen-Expedition von 1911. Die Brücke bricht, Tomasz wird gerettet, doch der zweite
Schlitten stürzt in die Spalte. Das Zeichen liegt dreißig Kilometer zu weit im Norden. Am Morgen
führt Skadi sie von Stab zu Stab bis zu einer Eiswand mit einer Öffnung, aus der es nach
frischem Rauch riecht. Von drinnen pfeift jemand.

**Wichtige Fakten**
- Proviant und Funkgerät sind verloren.
- Lindqvist hat in der Spalte Halvorsens Stiefel gesehen und es den anderen noch nicht gesagt.
- Ziel war die Station Hvitnes.
- Der rote Stoff ist an einer Seite geschnitten, nicht gerissen.
- Skadi wedelt, als kenne sie den, der drinnen ist.
- Die Aurelie war schon im Februar gesunken.""",
}
CASES = load("approval")


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_a_good_summary_has_every_fact(case):
    grade = facts.grade(case.book.approval, SUMMARIES[case.id])
    assert grade.missed == []


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_each_fact_is_missed_when_its_sentences_are_gone(case):
    """Every fact depends on what the summary says: without the sentences that state it, it is
    no longer found."""
    for fact in case.book.approval:
        kept = [s for s in facts._sentences(SUMMARIES[case.id]) if not facts.grade([fact], s).found]
        assert facts.grade([fact], ". ".join(kept)).critical_missed == (
            [fact.id] if fact.critical else []
        ), fact.id


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_the_summary_of_another_chapter_has_almost_nothing(case):
    others = [text for name, text in SUMMARIES.items() if name != case.id]
    for text in others:
        grade = facts.grade(case.book.approval, text)
        assert len(grade.found) <= 1, grade.found


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_the_expected_facts_state_themselves(case):
    text = "\n".join(f"- {f.fact}" for f in case.book.approval)
    assert facts.grade(case.book.approval, text).missed == []
