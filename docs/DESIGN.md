# Design notes

We studied the public websites of three products and took principles from them, not artwork, text or code.

| Reference | What it does well | How we used it |
|---|---|---|
| Stripe | Thin lines hold every page together. A two-tone headline sits under a real number. One bold moving graphic. | The page rails, the headline style, and the live total above the first headline |
| Linear | The first screen shows the product working. Navigation is quiet. Pages change at once. | The working view on the first page, and pages that open without reloading |
| Attio | An agent product shown through its evidence. Bordered cells. A side index that follows the reader. | The agents list, the evidence cards, and the index on reading pages |

## Our own idea

The moving picture is our logo's ring, rebuilt from real days. Each bar is one day of New York taxi revenue, measured from zero. Navy is the earlier month and teal is the later one.

## Rules we follow

- Teal pushed the total up, navy pushed it down, and hatched amber is unexplained. Every bar also has its signed amount beside it, so colour is never the only clue.
- Content is in the HTML before any script runs. Movement never hides it.
- Movement stops for people who ask their device for less motion, and the ring has a pause button.
- Buttons are at least 44 pixels tall on phones, and everything works with a keyboard.
