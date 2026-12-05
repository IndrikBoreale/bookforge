// Hand-written test material for the live suite, so only the flow under test calls Claude.
// The two chapters contradict each other on purpose: Mara's eyes are green in the script, the
// Story Bible and chapter 1, but blue in chapter 2. The whole-book review should find that.

export const SCRIPT = `# Die Nebelküste

Mara Lindqvist hütet den Leuchtturm von Skarvik, seit ihr Vater im Nebel verschwand. Sie hat
grüne Augen wie die See vor dem Sturm. Ihr Jugendfreund Jonas Brekke ist Fischer am Hafen und
fährt das Boot "Sildra". Die Ordensmeisterin Ilse Varg führt den Orden der Grauen Laterne, der
das Licht des Leuchtturms für sich fordert.

Als fremde Schiffe ohne Flagge vor der Küste auftauchen, warnt Jonas Mara vor dem Orden. Mara
findet das Logbuch ihres Vaters und erfährt, dass er dem Orden einst die Treue geschworen hatte.
Sie muss entscheiden, wem sie das Licht leiht.
`

/** Names the script analysis must find (TD-005). */
export const CHARACTERS = ['Mara Lindqvist', 'Jonas Brekke', 'Ilse Varg']

export const OUTLINE = [
  {
    title: 'Das Feuer',
    goal: 'Mara hält das Licht allein am Brennen.',
    events: 'Sturmnacht im Leuchtturm; im Morgengrauen liegt ein Schiff ohne Flagge vor Skarvik.',
  },
  {
    title: 'Fremde Segel',
    goal: 'Die Fremden kommen an Land.',
    events: 'Jonas warnt Mara am Hafen vor dem Orden der Grauen Laterne.',
  },
]

/** A two-scene plan in the format of the scene board. */
export const SCENES = `1. **Sturmnacht**
   POV: Mara | Ort: Leuchtturm | Zeit: Nacht | Figuren: Mara Lindqvist
   Mara kämpft gegen den Sturm um das Licht und denkt an ihren verschwundenen Vater.

2. **Das fremde Schiff**
   POV: Mara | Ort: Klippen | Zeit: Morgengrauen | Figuren: Mara Lindqvist, Jonas Brekke
   Ein Schiff ohne Flagge liegt vor Skarvik; Jonas kommt den Klippenpfad herauf.`

export const CHAPTER_1 = `Der Sturm kam kurz nach Mitternacht. Mara Lindqvist stand oben in der Laterne des Leuchtturms und hörte, wie der Wind an den Scheiben riss. Sie putzte das Glas, bis ihre Arme schmerzten, denn ein trübes Licht war für die Boote draußen so gut wie keines.

Ihr Vater hatte ihr beigebracht, dass das Feuer nie erlöschen darf. Seit er im Nebel verschwunden war, hielt sie es allein am Brennen. Manchmal sprach sie mit ihm, während sie Öl nachfüllte, und manchmal antwortete der Wind.

Im Fenster sah sie ihr Spiegelbild: müde, das Haar nass vom Regen, und ihre grünen Augen, die er immer die Farbe der See vor dem Sturm genannt hatte. Sie wandte sich ab.

* * *

Als der Morgen graute, legte sich der Wind. Mara trat hinaus auf die Galerie. Unten in der Bucht von Skarvik lag ein Schiff, schwarz und schmal, ohne Flagge am Mast. Niemand im Dorf besaß ein solches Schiff.

Auf dem Klippenpfad erkannte sie eine Gestalt, die heraufstieg. Es war Jonas Brekke, der Fischer, mit dem sie als Kind am Hafen gespielt hatte. Er winkte nicht. Er ging schneller, als sie ihn je hatte gehen sehen.`

export const CHAPTER_2 = `Jonas wartete am Fuß der Treppe, die Mütze in den Händen. Hinter ihm schaukelte die Sildra an ihrem Tau, sein Boot, das er nach seiner Großmutter benannt hatte.

"Sie sind vom Orden", sagte er. "Die Graue Laterne. Sie fragen nach dem Leuchtturm."

Mara sah an ihm vorbei auf die Männer in grauen Mänteln, die am Kai standen. Sie spürte, wie ihre blauen Augen sich verengten, wie immer, wenn sie Angst hatte und es nicht zeigen wollte.

"Was wollen sie?"

"Das Licht", sagte Jonas. "Ilse Varg selbst ist an Bord."

* * *

Am Abend saß Mara über dem Logbuch ihres Vaters. Die letzten Seiten waren mit einer Schrift gefüllt, die sie kaum wiedererkannte. Zwischen Windstärken und Ölmengen stand ein Satz, den sie dreimal lesen musste: Ich habe der Grauen Laterne die Treue geschworen.

Sie klappte das Buch zu und stieg hinauf zum Feuer. Draußen lag das fremde Schiff still in der Bucht, und auf seinem Deck brannte eine einzige graue Laterne.`
