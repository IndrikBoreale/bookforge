import { useTranslation } from 'react-i18next'
import type { OverallInsight } from '../costsApi'
import { useFormat } from '../useFormat'

/** The characters per token the estimates use, and where the number comes from. */
export default function CalibrationNote({ calibration }: { calibration: OverallInsight['calibration'] }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const values = { chars: fmt.number(calibration.chars_per_token, 2), calls: fmt.number(calibration.calls) }
  return (
    <p className="muted">
      {t(calibration.measured ? 'costs.calibrationMeasured' : 'costs.calibrationDefault', values)}
    </p>
  )
}
