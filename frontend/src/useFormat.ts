import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'

export type DateStyle = 'short' | 'medium'

/**
 * Number, date and money formatting in the UI language:
 * `const fmt = useFormat()`, then `fmt.number(1234)`, `fmt.number(3.14159, 1)` (at most one
 * decimal), `fmt.percent(0.42)` ("42 %"), `fmt.date(iso)` (short date and time),
 * `fmt.date(iso, 'medium')` and `fmt.money(usd)` (USD with two decimals, two significant
 * digits below one cent), `fmt.moneyShort(usd)` (whole dollars from 100 on, for little space).
 */
export function useFormat() {
  const { i18n } = useTranslation()
  const lang = i18n.language
  return useMemo(() => {
    const numbers = new Map<number, Intl.NumberFormat>()
    const dates = {
      short: new Intl.DateTimeFormat(lang, { dateStyle: 'short', timeStyle: 'short' }),
      medium: new Intl.DateTimeFormat(lang, { dateStyle: 'medium', timeStyle: 'short' }),
    }
    const percent = new Intl.NumberFormat(lang, { style: 'percent', maximumFractionDigits: 0 })
    const money = new Intl.NumberFormat(lang, {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })
    const wholeMoney = new Intl.NumberFormat(lang, { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })
    const smallMoney = new Intl.NumberFormat(lang, { style: 'currency', currency: 'USD', maximumSignificantDigits: 2 })

    const formatMoney = (usd: number) => (usd > 0 && usd < 0.01 ? smallMoney.format(usd) : money.format(usd))

    return {
      number(value: number, maximumFractionDigits = 3) {
        let format = numbers.get(maximumFractionDigits)
        if (!format) {
          format = new Intl.NumberFormat(lang, { maximumFractionDigits })
          numbers.set(maximumFractionDigits, format)
        }
        return format.format(value)
      },
      percent: (value: number) => percent.format(value),
      date: (value: string | number | Date, style: DateStyle = 'short') => dates[style].format(new Date(value)),
      money: formatMoney,
      moneyShort: (usd: number) => (usd >= 100 ? wholeMoney.format(usd) : formatMoney(usd)),
    }
  }, [lang])
}
