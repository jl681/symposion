import { Scale } from 'lucide-react'

export function Portrait({id, size = 50}: {id: string; size?: number}) {
  const stoic = id === 'epictetus'
  return <span aria-hidden className={'portrait ' + id} style={{width: size, height: size}}>
    {id === 'chair' ? <Scale size={size / 2} /> : id === 'mill' ? 'M' :
      <svg viewBox="0 0 80 80" fill="currentColor">
        <g transform={stoic ? 'translate(80) scale(-1 1)' : undefined}>
          <path d="M10 80Q14 69 33 64L35 55Q24 54 22 48L24 44L22 42L23 38L18 36Q17 35 24 26Q24 11 40 10C60 8 67 26 56 43L55 55L59 62L74 72L79 80Z"/>
          {stoic ? <path d="M22 40Q32 38 36 32Q42 35 46 32L44 53Q33 69 21 62Q17 54 22 40M48 31Q52 18 59 23Q65 32 58 47L52 53Z"/> :
            <path d="M22 25Q17 22 22 17Q19 11 27 11Q28 5 35 8Q41 1 47 7Q53 5 56 11Q64 10 62 16Q69 19 64 25Q70 30 63 35Q66 42 58 45L55 52L50 34Q38 30 33 19ZM22 40Q35 40 42 29L45 42Q39 60 22 58Q18 54 22 40"/>}
          <g stroke="var(--disc)" strokeLinecap="round" strokeWidth="1.3" fill="none">
            <path d="M24 27L34 26L29 28L26 28M22 38L27 37M23 43Q29 40 36 45M24 46L28 46M31 31L29 33M47 33C55 25 57 35 49 39M51 33L49 36M36 38L42 34M21 71Q30 72 54 55M20 77L38 68M43 81L59 64M51 78L60 68M30 80L53 61"/>
            {stoic ? <path d="M23 50Q22 56 25 59M28 50L28 58M33 49Q34 54 31 59M39 45L36 54M52 27L56 24M58 33L59 29M56 38L54 43M28 20L35 19"/> :
              <path d="M25 20Q30 21 31 15M31 11Q37 9 36 16M38 20Q45 20 43 14M44 10Q52 9 50 15M47 23Q55 16 56 22M57 14L60 19M38 25L44 28M61 25L58 30M24 50Q25 55 28 54M30 49Q36 51 35 46M39 41L41 38"/>}
          </g>
        </g>
      </svg>}
  </span>
}
