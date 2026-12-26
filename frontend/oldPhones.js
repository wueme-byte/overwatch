// Старые iPhone (до iOS 16.2) не понимают color-mix() и выбрасывают такое свойство целиком: 26.12.2026 окно выбора
// коллекции осталось без фона и просвечивало. При сборке дописываем рядом запасной цвет — в стилях о нём думать не надо.
const MIX = /color-mix\(in srgb, (var\([^)]*\)) (\d+)%, ([^()]+)\)/g
const OLD = 'not (color: color-mix(in srgb, red 50%, blue))'

export const plainColor = value => value.replace(MIX, (_, color, part, other) => {
  if (other.trim() !== 'transparent') return part >= 50 ? color : other.trim()
  return part >= 40 ? color : `rgba(255, 255, 255, ${(part * 0.006).toFixed(2)})`      // слабый оттенок — нейтральный
})

export const oldPhones = () => ({
  postcssPlugin: 'old-phones',
  Once(root, { AtRule, Rule }) {
    const rules = []
    root.walkRules(r => { if (r.nodes.some(d => d.type === 'decl' && d.value.includes('color-mix('))) rules.push(r) })
    for (const r of rules) {
      const plain = new Rule({ selector: r.selector })
      r.each(d => { if (d.type === 'decl' && d.value.includes('color-mix(')) plain.append(d.clone({ value: plainColor(d.value) })) })
      r.after(new AtRule({ name: 'supports', params: OLD, nodes: [plain] }))
    }
  },
})
