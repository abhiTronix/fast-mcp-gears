/* Colour the command at the start of a line. Pygments leaves these words plain. */
document$.subscribe(() => {
  const blocks = ".language-sh code, .language-text code, .language-powershell code"
  for (const code of document.querySelectorAll(blocks)) {
    let wanted = true  // false in the lines that continue a command
    for (const line of code.querySelectorAll("a[id^=__codelineno]")) {
      let first = line.nextSibling
      if (first?.matches?.(".w")) first = first.nextSibling  // indent
      if (wanted && first?.nodeType === Node.TEXT_NODE) {
        const word = first.data.match(/\S+/)
        if (word) {
          const rest = first.splitText(word.index)
          rest.splitText(word[0].length)
          const span = document.createElement("span")
          span.className = "fmg-cmd"
          rest.replaceWith(span)
          span.append(rest)
          wanted = false
        }
      } else if (wanted && first?.matches?.(".n, .nb")) {
        first.classList.add("fmg-cmd")
        wanted = false
      }
      let text = ""
      for (let n = line.nextSibling; n && n.nodeName !== "A"; n = n.nextSibling) text += n.textContent
      if (!text.endsWith("\\\n")) wanted = true
    }
  }
})
