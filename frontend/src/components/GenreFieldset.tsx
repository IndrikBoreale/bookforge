import { useTranslation } from 'react-i18next'
import type { Genre, Project } from '../api'
import type { Anglicisms, Spice, Subgenre } from '../projectsApi'
import GenreMixGrid from './GenreMixGrid'
import GenreOptions from './GenreOptions'
import GenreRecipes from './GenreRecipes'
import Collapsible from './ui/Collapsible'
import InfoTip, { TipField } from './ui/InfoTip'
import { toList, type GenreSettings } from '../useGenreSettings'

/** Genre, subgenre, mixed-in genres and guidelines of the settings form. */
export default function GenreFieldset({
  project,
  settings,
  failed,
}: {
  project: Project
  settings: GenreSettings
  /** The form around it could not be saved */
  failed: boolean
}) {
  const { t } = useTranslation()
  const {
    genre, subgenre, anglicisms, infoDump, spice, usesSpice, disabled, custom, extraSubgenres, edit, info,
    extraInfos, activeExtras, guidelines, criteria, texts, changeGenre, toggleExtra, toggleGuideline, rulesChanged, fill,
    applyRecipe, subOf, language,
  } = settings

  /** Tone of a subgenre plus how many own rules it adds. */
  function subTip(sub: Subgenre | undefined) {
    if (!sub) return t('settings.subgenreTipNone')
    const extra = sub.guidelines.length + sub.review_criteria.length
    return (
      <>
        {sub.tone}
        {extra > 0 && (
          <>
            <br />
            {t('settings.subgenreExtras', { guidelines: sub.guidelines.length, criteria: sub.review_criteria.length })}
          </>
        )}
      </>
    )
  }

  const subSelect = (subs: Subgenre[], value: string, onChange: (v: string) => void) => (
    <select value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{t('settings.subgenreNone')}</option>
      {subs.map((s) => (
        <option key={s.id} value={s.id} title={s.tone}>
          {s.label}
        </option>
      ))}
    </select>
  )

  const ownRules = toList(custom).length

  return (
    <fieldset className="stack genre-settings">
      <legend>{t('settings.genreHeading')}</legend>
      <p className="muted">{t('settings.genreIntro')}</p>
      {!project.genre && <p className="hint warn">{t('settings.genreMissing')}</p>}
      <div className="row">
        <TipField label={t('settings.genreHeading')} tip={info?.description ?? t('settings.genreTipNone')}>
          <select
            value={genre}
            onChange={(e) => changeGenre(e.target.value as Genre)}
            required
            disabled={!!project.series}
            title={project.series ? t('errors.series.shared_setting') : undefined}
          >
            <option value="" disabled>
              {t('genre.choose')}
            </option>
            <GenreOptions />
          </select>
        </TipField>
        {info && (
          <TipField label={t('settings.subgenre')} tip={subTip(info.subgenres.find((s) => s.id === subgenre))}>
            {subSelect(info.subgenres, subgenre, (v) => edit({ subgenre: v }))}
          </TipField>
        )}
        <TipField label={t('settings.anglicisms')} tip={info?.anglicisms[anglicisms] ?? t('settings.anglicismsTip')}>
          <select value={anglicisms} onChange={(e) => edit({ anglicisms: e.target.value as Anglicisms })}>
            {(['low', 'medium', 'high'] as const).map((a) => (
              <option key={a} value={a}>
                {t(`settings.anglicismsLevel.${a}`)}
              </option>
            ))}
          </select>
        </TipField>
        <TipField label={t('settings.infoDump')} tip={t('settings.infoDumpHint')}>
          <input
            type="number"
            min={40}
            max={400}
            step={10}
            value={infoDump}
            onChange={(e) => edit({ infoDump: Number(e.target.value) })}
          />
        </TipField>
        {usesSpice && (
          <TipField label={t('settings.spice')} tip={t('settings.spiceHint')}>
            <select value={spice} onChange={(e) => edit({ spice: e.target.value as Spice })}>
              {(['clean', 'sensual', 'explicit'] as const).map((s) => (
                <option key={s} value={s}>
                  {t(`settings.spiceLevel.${s}`)}
                </option>
              ))}
            </select>
          </TipField>
        )}
      </div>
      {project.genre && genre !== project.genre && <p className="hint warn">{t('settings.genreChange')}</p>}
      {/* A volume's genre is fixed by its series, and every recipe sets a genre */}
      {!project.series && <GenreRecipes language={language} hasChoice={!!genre} keepsRules onApply={applyRecipe} />}
      {genre && (
        <>
          <h4 className="tip-row">
            {t('settings.mixHeading')}
            <InfoTip text={t('settings.mixIntro')} />
          </h4>
          <GenreMixGrid genre={genre} selected={activeExtras} onToggle={toggleExtra} />
          <div className="row">
            {activeExtras.map((g) => {
              const extra = extraInfos[g]
              if (!extra) return null
              return (
                <TipField
                  key={g}
                  label={t('settings.extraSubgenre', { genre: t(`genre.${g}`) })}
                  tip={subTip(subOf(extra))}
                >
                  {subSelect(extra.subgenres, extraSubgenres[g] ?? '', (v) =>
                    edit({ extraSubgenres: { ...extraSubgenres, [g]: v } }),
                  )}
                </TipField>
              )
            })}
          </div>
        </>
      )}
      {info && genre && (
        <Collapsible
          id="genre-guidelines"
          inner
          title={t('settings.guidelines')}
          state={[
            t('settings.guidelinesState', { active: guidelines.filter((g) => !disabled.includes(g.key)).length, all: guidelines.length }),
            ownRules > 0 && t('settings.ownRulesState', { count: ownRules }),
          ].filter(Boolean).join(', ')}
          tip={t('settings.guidelinesTip')}
          unsaved={rulesChanged}
          reasons={[failed && rulesChanged]}
        >
          <p className="muted">{t('settings.guidelinesIntro')}</p>
          {guidelines.map((g, i) => (
            <div key={g.key}>
              {activeExtras.length > 0 && g.genre !== guidelines[i - 1]?.genre && (
                <h5>{t(`genre.${g.genre}`)}</h5>
              )}
              {g.sub && g.sub !== guidelines[i - 1]?.sub && (
                <h5>{t('settings.subgenreGuidelines', { subgenre: g.sub.label })}</h5>
              )}
              <div className="tip-row">
                <label className="check">
                  <input
                    type="checkbox"
                    checked={!disabled.includes(g.key)}
                    onChange={(e) => toggleGuideline(g.key, e.target.checked)}
                  />
                  {fill(g.text)}
                </label>
                <InfoTip
                  text={
                    g.replacedBy
                      ? t('settings.originReplaced', { subgenre: g.replacedBy.label, genre: t(`genre.${g.genre}`) })
                      : g.sub
                        ? t('settings.originSubgenre', { subgenre: g.sub.label, genre: t(`genre.${g.genre}`) })
                        : t('settings.originGenre', { genre: t(`genre.${g.genre}`) })
                  }
                />
              </div>
            </div>
          ))}
          <TipField label={t('settings.custom')} tip={t('settings.originCustom')}>
            <textarea
              rows={3}
              placeholder={t('settings.customPlaceholder')}
              value={custom}
              onChange={(e) => edit({ custom: e.target.value })}
            />
          </TipField>
          <details>
            <summary>{t('settings.reviewCriteria')}</summary>
            <ul>
              {criteria.map((c) => (
                <li key={c.key}>{fill(c.text)}</li>
              ))}
            </ul>
          </details>
          <details>
            <summary>{t('settings.bibleHints')}</summary>
            <ul>
              {texts((i) => i.bible_hints).map((h) => (
                <li key={h}>{h}</li>
              ))}
            </ul>
          </details>
          <details>
            <summary>{t('settings.languageNotes')}</summary>
            <ul>
              {texts((i) => i.language_notes).concat(info.anglicisms[anglicisms]).map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          </details>
        </Collapsible>
      )}
    </fieldset>
  )
}
