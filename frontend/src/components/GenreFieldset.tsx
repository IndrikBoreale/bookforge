import { useTranslation } from 'react-i18next'
import type { Genre, Project } from '../api'
import type { Anglicisms, Spice } from '../projectsApi'
import GenreMixGrid from './GenreMixGrid'
import GenreOptions from './GenreOptions'
import type { GenreSettings } from '../useGenreSettings'

/** Genre, subgenre, mixed-in genres and guidelines of the settings form. */
export default function GenreFieldset({ project, settings }: { project: Project; settings: GenreSettings }) {
  const { t } = useTranslation()
  const {
    genre, subgenre, setSubgenre, anglicisms, setAnglicisms, infoDump, setInfoDump, spice, setSpice,
    usesSpice, disabled, custom, setCustom, extraSubgenres, setExtraSubgenres, info, extraInfos,
    activeExtras, guidelines, criteria, texts, changeGenre, toggleExtra, toggleGuideline, fill,
  } = settings
  return (
    <fieldset className="stack genre-settings">
      <legend>{t('settings.genreHeading')}</legend>
      <p className="muted">{t('settings.genreIntro')}</p>
      {!project.genre && <p className="hint">{t('settings.genreMissing')}</p>}
      <div className="row">
        <label>
          {t('settings.genreHeading')}
          <select value={genre} onChange={(e) => changeGenre(e.target.value as Genre)} required>
            <option value="" disabled>
              {t('genre.choose')}
            </option>
            <GenreOptions />
          </select>
        </label>
        {info && (
          <label>
            {t('settings.subgenre')}
            <select value={subgenre} onChange={(e) => setSubgenre(e.target.value)}>
              <option value="">{t('settings.subgenreNone')}</option>
              {info.subgenres.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.label}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          {t('settings.anglicisms')}
          <select value={anglicisms} onChange={(e) => setAnglicisms(e.target.value as Anglicisms)}>
            {(['low', 'medium', 'high'] as const).map((a) => (
              <option key={a} value={a}>
                {t(`settings.anglicismsLevel.${a}`)}
              </option>
            ))}
          </select>
        </label>
        <label title={t('settings.infoDumpHint')}>
          {t('settings.infoDump')}
          <input
            type="number"
            min={40}
            max={400}
            step={10}
            value={infoDump}
            onChange={(e) => setInfoDump(Number(e.target.value))}
          />
        </label>
        {usesSpice && (
          <label title={t('settings.spiceHint')}>
            {t('settings.spice')}
            <select value={spice} onChange={(e) => setSpice(e.target.value as Spice)}>
              {(['clean', 'sensual', 'explicit'] as const).map((s) => (
                <option key={s} value={s}>
                  {t(`settings.spiceLevel.${s}`)}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {project.genre && genre !== project.genre && <p className="hint">{t('settings.genreChange')}</p>}
      {genre && (
        <>
          <h4>{t('settings.mixHeading')}</h4>
          <p className="muted">{t('settings.mixIntro')}</p>
          <GenreMixGrid genre={genre} selected={activeExtras} onToggle={toggleExtra} />
          <div className="row">
            {activeExtras.map((g) => {
              const extra = extraInfos[g]
              if (!extra) return null
              return (
                <label key={g}>
                  {t('settings.extraSubgenre', { genre: t(`genre.${g}`) })}
                  <select
                    value={extraSubgenres[g] ?? ''}
                    onChange={(e) => setExtraSubgenres((subs) => ({ ...subs, [g]: e.target.value }))}
                  >
                    <option value="">{t('settings.subgenreNone')}</option>
                    {extra.subgenres.map((sub) => (
                      <option key={sub.id} value={sub.id}>
                        {sub.label}
                      </option>
                    ))}
                  </select>
                </label>
              )
            })}
          </div>
        </>
      )}
      {info && genre && (
        <>
          {subgenre && <p className="muted">{info.subgenres.find((s) => s.id === subgenre)?.tone}</p>}
          {activeExtras.map((g) => {
            const tone = extraInfos[g]?.subgenres.find((sub) => sub.id === extraSubgenres[g])?.tone
            return tone ? (
              <p key={g} className="muted">
                {tone}
              </p>
            ) : null
          })}
          <h4>{t('settings.guidelines')}</h4>
          <p className="muted">{t('settings.guidelinesIntro')}</p>
          {guidelines.map((g, i) => (
            <div key={g.key}>
              {activeExtras.length > 0 && g.genre !== guidelines[i - 1]?.genre && (
                <h5>{t(`genre.${g.genre}`)}</h5>
              )}
              {g.sub && g.sub !== guidelines[i - 1]?.sub && (
                <h5>{t('settings.subgenreGuidelines', { subgenre: g.sub.label })}</h5>
              )}
              <label className="check">
                <input
                  type="checkbox"
                  checked={!disabled.includes(g.key)}
                  onChange={(e) => toggleGuideline(g.key, e.target.checked)}
                />
                {fill(g.text)}
              </label>
            </div>
          ))}
          <label>
            {t('settings.custom')}
            <textarea
              rows={3}
              placeholder={t('settings.customPlaceholder')}
              value={custom}
              onChange={(e) => setCustom(e.target.value)}
            />
          </label>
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
        </>
      )}
    </fieldset>
  )
}
