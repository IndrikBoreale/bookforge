import { useTranslation } from 'react-i18next'

/** Chapter number input; empty means "flexible" (Claude places it where it fits). */
export function ChapterField({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  const { t } = useTranslation()
  return (
    <label>
      {label}
      <input
        type="number"
        min={1}
        max={200}
        placeholder={t('outline.flexible')}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  )
}
