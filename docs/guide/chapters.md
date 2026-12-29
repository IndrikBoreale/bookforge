<!--
readme:
- section: write
  order: 10
  name: Chapter pipeline
  text: 'For each chapter: notes, a scene plan that Claude suggests and you edit, a draft streamed
    live that goes on when you leave the chapter, revisions with your feedback, and your approval.
    The context includes the script, Story Bible, style rules and summaries of all previous chapters.'
  links: '[Spec](docs/features/chapters.md)'
- section: write
  order: 20
  name: Chapter workspace
  text: 'The chapter text stays in the centre: a step bar on top shows Plan → Draft → Check → Approval
    with the words so far and the one button for the current step. The scene plan and the tools you
    use all the time (check, revise, editorial review, versions) are listed on the right, the others
    (autopilot, beta readers, style model, proposals) under "More tools".'
  links: '[Spec](docs/features/ui-workspace.md)'
- section: write
  order: 30
  name: Planning ahead and review workflow
  text: Create all chapters from the outline and approve their scene plans in advance. Each chapter
    then moves through planned, plan approved, written, checked and approved, so you always see what
    is still open.
  links: '[Spec](docs/features/chapters.md#m31-chapter-planning-ahead-and-review-workflow)'
- section: write
  order: 40
  name: Clarifying questions
  text: Before a draft, Claude checks the chapter plan against the script, Story Bible and earlier
    chapters and asks you a few multiple-choice questions about open points. Your answers go into
    the draft and, if you like, into the Story Bible.
  links: '[Spec](docs/features/clarify.md)'
- section: write
  order: 50
  name: What Claude sees
  text: Before a draft, the chapter view shows every part of the context Claude receives (script,
    Story Bible, earlier chapters, scene plan, style examples) with its share of tokens and the estimated
    cost. You can leave out per-chapter parts you don't need for this draft. While the draft is written,
    a step bar shows what Claude is doing, the scene being written is highlighted in the scene plan,
    and the real token use and cost are shown at the end.
  links: '[Spec](docs/features/writing-insight.md)'
- section: write
  order: 60
  name: Passage rewrite and version diff
  text: Select a passage and let Claude rewrite only that part, optionally in up to three variants
    side by side to pick from. Every version of a chapter is kept and can be compared side by side.
  links: '[Spec](docs/features/chapters.md#m16-version-diff-and-passage-rewrite)'
- section: check
  order: 40
  name: Focus mode
  text: One click turns the chapter text into a full-screen writing column without sidebars or panels;
    the line you are writing stays in the middle of the screen, and a faded bar shows the progress
    to the chapter's word target. Escape takes you back.
  links: '[Spec](docs/features/editor-insight.md)'
- section: check
  order: 50
  name: Scene board
  text: A chapter's scene plan appears as cards with point of view, place, time, characters and what
    happens; drag them into a new order, add, edit or remove scenes, and switch to the plain text
    whenever you like.
  links: '[Spec](docs/features/story-overview.md)'
- section: check
  order: 60
  name: Chapter briefing
  text: On top of every chapter, one card tells you how the previous chapter ended, which plot threads
    and setups are due or overdue here, where the chapter's characters stand according to the timeline,
    and what happened to the chapter lately.
  links: '[Spec](docs/features/story-overview.md)'
-->

# Writing chapters

Chapters are written one after another. Each chapter moves through the same steps: plan (notes and scene plan), approve the plan, draft, revise, automatic check, your own review and approval. On approval Claude writes a summary that later chapters remember, and BookForge learns from your corrections.

## What it does

- **Chapter workspace**: the chapter text stays in the middle. A thin step bar on top shows **Plan → Draft → Check → Approval**, the words so far and the one button for the current step. Everything else opens from the tool rail on the right: the approved scene plan above the text, and one tool at a time beside it. The tools you need less often are under **More tools**.
- **Planning ahead**: creates a planned chapter for every outline entry and lets Claude write all scene plans in the background.
- **Workflow status**: every chapter shows its step: **planned** (*geplant*), **plan approved** (*Plan freigegeben*), **review needed** (*Prüfung nötig*), **automatic check done** (*automatisch geprüft*) and **human check done · accepted** (*menschlich geprüft · akzeptiert*).
- **Briefing**: a card on top of the chapter with how the previous chapter ended, which plot threads and setups are due or overdue, where the characters stand, and the latest activity on the chapter.
- **Scene board**: the scene plan as cards with title, point of view, place, time, characters and what happens; reorder, add, edit and remove scenes, or switch to plain text.
- **Clarifying questions**: before the first draft Claude checks the plan against script, Story Bible and earlier chapters and asks multiple-choice questions about open points.
- **What Claude sees**: shows every part of the context Claude receives with its token share and the estimated cost, and lets you leave out parts for this draft. While drafting, a step bar shows progress and highlights the scene being written.
- **Draft, revise, rewrite**: the draft streams live into the editor, and Claude goes on writing when you leave the chapter or close the page. Revise it with feedback, rewrite it from scratch, or edit it by hand.
- **Passage rewrite**: rewrites only a selected passage, optionally in up to three variants side by side.
- **Versions and diff**: every version is kept; compare any two inline or side by side and load an old one back into the editor.
- **Unsaved changes**: BookForge asks before you leave a chapter with something you have not saved yet: title, notes, scene plan, text, an answer to Claude's questions, autopilot settings, or feedback, instructions and decisions you typed for Claude.
- **Focus mode**: a full-screen writing column without panels; the current line stays in the middle and a faint bar shows progress to the word target.

## Where to find it

- Project page → tab **Chapters** (*Kapitel*) in the area **Write** (*Schreiben*): the card **Plan chapters ahead** (*Kapitel vorausplanen*), the chapter list with status and progress, the activity feed, and **Plan chapter … by hand** (*Kapitel … von Hand planen*).
- Click a chapter to open the **chapter view**:
  - On top, the step bar **Plan → Draft → Check → Approval** (*Plan → Entwurf → Prüfung → Abnahme*) with the way back to **All chapters** (*Alle Kapitel*), the number of words and the current step's button, e.g. **Approve plan** (*Plan freigeben*), **Write chapter with Claude** (*Kapitel mit Claude schreiben*), **Run automatic check** (*Automatische Prüfung starten*) or **Complete human check and accept** (*Menschliche Prüfung abschließen und akzeptieren*).
  - Below it the plan card **Chapter … · Plan** (*Kapitel … · Plan*) with the **Briefing for this chapter** (*Briefing zu diesem Kapitel*), title, notes, **Scene plan** (*Szenenplan*) and **Questions from Claude** (*Rückfragen von Claude*). Once you approve the plan, the card makes room for the text: **Scene plan** (*Szenenplan*) at the top of the tool rail opens it in the same place and closes it again, also while a tool is open.
  - In the middle the chapter text with **Focus** (*Fokus*), **What Claude sees** (*Was Claude sieht*) and **Rewrite passage** (*Passage neu schreiben*), and below it the summary, **Reopen** and **Delete chapter**.
  - On the right the tool rail **Chapter tools** (*Werkzeuge des Kapitels*): **Scene plan** (*Szenenplan*, once the plan is approved, with the number of Claude's questions still open), **Check** (*Prüfung*, with the number of open logic errors from the whole-book review), **Revise** (*Überarbeiten*), **Editorial review** (*Lektorat*) and **Versions** (*Versionen*). **More tools** (*Weitere Werkzeuge*) adds **Autopilot** (settings behind the gear button), **Beta readers** (*Testleser*), **Local style model** (*Stilmodell*) and **Story bible proposals** (*Vorschläge für die Story Bible*). Only the tools that apply to the chapter's step are shown.
- The open tool is part of the address (`?panel=check`), so a link or bookmark opens the chapter with that tool; `?panel=plan` opens the scene plan.
- The **Overview** (*Übersicht*) of the book names the next open chapter with its current step and opens it. `Ctrl+K` jumps to any chapter; inside a chapter it also offers **Open scene plan** (*Szenenplan öffnen*), **Check chapter** (*Kapitel prüfen*) and **Start autopilot** (*Autopilot starten*), which open that part of the chapter. Which chapter is open stands in the project header, next to the tab **Chapters** that leads back to the list.

## How to use it

1. **Plan ahead.** In **Chapters**, the card **Plan chapters ahead** lists what is still missing (analysed script, outline, Story Bible, timeline). Click **Create chapters from the outline** (*Kapitel aus dem Buchplan anlegen*), then **Create scene plans for … chapters**. The job runs in the background; **Stop** (*Anhalten*) pauses it.
2. **Check the plan.** Open chapter 1. Read the briefing, then the **Notes for this chapter** and the **Scene plan**. In the **Cards** (*Karten*) view, drag scenes into a new order, click a card to edit it, or use **Add scene** (*Szene hinzufügen*). Without a scene plan, click **Create scene plan with Claude** (*Szenenplan mit Claude erstellen*). **Recreate scene plan** (*Szenenplan neu erstellen*) asks first, because the old plan cannot be restored, not even one you wrote yourself. While Claude writes it, the scene plan can be read but not changed; title and notes stay editable.
3. **Clarify.** Click **Clarify open points** (*Rückfragen klären*) in the plan card, before or after you approve the plan (then open **Scene plan** in the tool rail). Answer each question with an option or your own answer; choose **This chapter only** (*Nur für dieses Kapitel*) or **Also in the Story Bible** (*Auch in die Story Bible*), where the entry gets the question together with your answer. **Skip** (*Überspringen*) is fine.
4. **Approve the plan.** Click **Approve plan** (*Plan freigeben*) in the step bar. Notes and scene plan are now fixed and the card closes; **Edit plan again** in the **Scene plan** opened from the rail (*Plan wieder bearbeiten*) works as long as there is no text.
5. **Look at the context (optional).** Open **What Claude sees** to see the parts, tokens and estimated cost; untick parts you do not need for this draft, such as style examples.
6. **Draft.** Click **Write chapter with Claude** (*Kapitel mit Claude schreiben*) in the step bar. The text streams into the editor. You can leave the chapter, reload or close the page meanwhile: Claude goes on, the job list in the sidebar shows **Chapter text** (*Kapiteltext*), and when you open the chapter again you see the text so far or the finished one. **Cancel** (*Abbrechen*) stops Claude and saves nothing.
7. **Revise.** Edit by hand and **Save changes** (*Änderungen speichern*). Or open the **Revise** tool in the rail, write feedback ("more tension in scene 2, less dialogue") and click **Rewrite with this feedback** (*Mit dieser Rückmeldung neu schreiben*), or **Rewrite from scratch** (*Komplett neu schreiben*).
   If you leave the chapter before saving, a question appears: **Save and leave** (*Speichern und verlassen*), **Stay** (*Bleiben*) or **Discard** (*Verwerfen*). Feedback, instructions, decisions and edited fixes that you typed for Claude are stored nowhere: for them the question offers only **Stay** and **Leave anyway** (*Trotzdem verlassen*).
8. **Rewrite a passage.** Select text in the editor, optionally write an instruction and choose the **Number of variants** (*Anzahl der Varianten*), then **Rewrite selected passage** (*Markierte Passage neu schreiben*). **Accept** (*Übernehmen*), **Use this one** (*Diese übernehmen*) for a variant, or **Discard** (*Verwerfen*).
9. **Compare versions.** In the **Versions** tool, open **Compare versions** (*Versionen vergleichen*), choose **From** and **To**, and switch between **Inline** (*Im Text*) and **Side by side** (*Nebeneinander*). **Load into editor** (*In den Editor übernehmen*) restores an old version.
10. **Check.** Click **Run automatic check** (*Automatische Prüfung starten*) in the step bar: the **Check** tool opens and lists the findings; **Check again** (*Erneut prüfen*) there after edits. See [Checks and review](checks-and-review.md). Confirm or reject names in **Story bible proposals** under **More tools**; the list is open if names are waiting.
11. **Approve.** Click **Complete human check and accept** in the step bar (*Menschliche Prüfung abschließen und akzeptieren*). While the approval runs, the text can be read but not changed, also after you reload the page or open the chapter in a second tab; if it fails, you can go on editing. Afterwards the chapter is locked; Claude writes its summary, proposes timeline and thread updates, and the learning step compares your final text with Claude's last version. **Reopen** (*Wieder öffnen*) unlocks the last chapter again. Its plan stays approved: if the page still holds a title, notes or scene plan that you typed before the chapter was accepted in another tab, BookForge asks first, because they are lost then. It also asks before Claude fixes a logic error in such a chapter or expands it while something you typed is not saved; dismissing the error keeps your input.

## Example

Chapter 9 should be the first kiss, but your scene plan only says "they talk at the lake". Claude's clarifying question asks: "Does Elin already know that Kai is leaving town?" with three options. You choose "No, she learns it in chapter 11" and save it to the Story Bible. The draft comes out at 2,100 of about 3,000 words, so you write feedback "slow down scene 3, more inner monologue from Elin" and rewrite. One paragraph of dialogue still feels stiff: you select it, choose 3 variants, and pick the second one.

## Tips and limits

- BookForge remembers whether you left **Scene plan** and **More tools** open, for all chapters: open them once and they stay. **More tools** also opens by itself when a link leads to one of its tools, the autopilot runs or names are waiting. If you close it then, it stays closed until something new arrives or you open or reload a chapter where that still applies.
- A dot at an entry of the rail means that something you typed there is not saved yet. A folded plan card says **not saved** (*nicht gespeichert*) instead. Closing a tool, the list or the scene plan loses nothing.
- In the rail, the arrow keys move between tools, Tab goes on to **More tools**, Enter opens one, and Escape or a second click closes it. Up to a window width of 1280 px the rail shows icons only (hover for the name); up to 1200 px it becomes a bar at the bottom, and tools open as a sheet below the text, which keeps its full width. In a narrow window the step bar shortens the number of words (1234/3000) and shows the other steps as dots.

- A chapter can only be drafted when its plan is approved, all earlier chapters are accepted and the script review has no open contradictions.
- If you leave the **Chapters** tab (*Kapitel*) with a title or notes for a chapter you plan by hand, BookForge asks: **Save and leave** (*Speichern und verlassen*), **Discard** (*Verwerfen*) or **Stay** (*Bleiben*). Saving creates the chapter.
- The question about unsaved changes means **Stay** when you press Escape or click beside it. While BookForge is still saving or writing something for this chapter, you cannot save from the question; once that is done and nothing is left to save, you leave automatically. **Discard** does not stop a save that is already under way: that text is still stored. When you reload or close the page, the browser asks in its own words and cannot save for you.
- While Claude writes a draft, a rewrite, a fix or an expansion, the chapter is locked in the tab that started it and in every tab you open or reload meanwhile, and it cannot be deleted or reopened, nor the book be replaced by a backup. Changes you had not saved in the tab that starts it are stored as a version of their own first. A tab that was open before notices when you come back to it; what you typed there stays, and Claude's text and yours are both kept in **Versions** once you save.
- When you come back to a tab or window, the chapter shows what was changed in another one meanwhile. Your unsaved input stays; if it would be lost, for example notes for a plan you approved elsewhere, a notice at the top says so and the page stays as it is. The same goes for the end of a text that Claude writes for another tab, and for a logic error you dismiss after the chapter was reopened elsewhere. Save or copy your input, then reload the page.
- A rewrite, a fix, an expansion and a new state check close what you typed for Claude in the tools (an instruction, a decision of your own, an edited fix). If there is any, BookForge says so before it starts; **Cancel** (*Abbrechen*) keeps it. The same goes for an answer of your own to Claude's questions before new questions and before the first draft: save it first, or the draft does not know it. The decision you start a fix with is used, so nothing is asked about it, and it is still there if the fix fails. If Claude cannot start at all, for example because you do not go over the budget, everything stays. Unsaved settings of the autopilot stay while Claude writes; accepting the chapter and **Edit plan again** (*Plan wieder bearbeiten*) drop them, after a question.
- Only **Cancel** stops Claude, there or in the job list; closing the page does not, so a draft you no longer want costs its full price unless you cancel it. What Claude has written until then is still charged. Once the new text is saved and Claude only looks for new names, there is nothing left to cancel; the previous text is in **Versions**.
- BookForge itself must keep running: if it is closed or restarted while Claude writes, the text so far is lost and the chapter keeps its last saved version. It does not start again by itself. The chapter tells you so, also if Claude failed while you were away, until you click **Got it** (*Verstanden*) or there is a newer text.
- Approval, scene plan and autopilot go on without you, too. Rewriting a selected passage does not: it stops when you leave the chapter.
- Saving a changed chapter text sets the chapter back to **review needed**, also from that question. Spaces or empty lines at the end of the text do not count as a change.
- The automatic check must run before you can accept a chapter.
- The book context (script, style) stays in Claude's prompt cache for an hour, so several drafts in one sitting are cheaper.
- To get the editorial comment for many chapters at once at half the price, use **Review all chapters** (*Alle Kapitel lektorieren*) on the tab **Whole book** (*Ganzes Buch*); see [Checks and review](checks-and-review.md).
- Passage rewrites are limited in length; for larger changes, revise the whole chapter.
- Variants cost about as many times more as there are variants.
- In focus mode, press Escape or click **Leave focus** (*Fokus verlassen*) to return.
- **Reopen** and **Delete chapter** (*Kapitel löschen*) only work for the last chapter, because later chapters build on earlier ones. To change an earlier accepted chapter, use **Fix error** from the whole-book review; see [Checks and review](checks-and-review.md).

Technical spec: [Chapters](../features/chapters.md)
Technical spec: [Clarifying questions and decision cards](../features/clarify.md)
Technical spec: [Writing insight](../features/writing-insight.md)
Technical spec: [Chapter workspace and UI polish](../features/ui-workspace.md)
