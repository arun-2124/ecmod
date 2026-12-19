import React, { useState } from 'react'
import { Volume2 } from 'lucide-react'
import { talk } from './bot'
import './helper.css'

export function Helper({
  tip,
  place,
  img = '/pip-speak.jpg',
}: {
  tip: string
  place: string
  img?: string
}) {
  const [error, setError] = useState(false)
  return (
    <div className="buddy">
      <img
        src={img}
        alt="Pip, your BlinkBridge guide"
        className="avatar"
        style={{
          objectFit: 'cover',
          objectPosition: '73% 34%',
          borderRadius: '50%',
          border: '2px solid #ff7400',
          boxShadow: '0 8px 20px #16180f28',
        }}
      />
      <div key={place}>
        {tip}
        {error && <div>English voice unavailable.</div>}
      </div>
      <button
        type="button"
        onClick={() => setError(!talk(tip))}
        aria-label="Read instructions aloud"
      >
        <Volume2 size={19} />
      </button>
    </div>
  )
}
