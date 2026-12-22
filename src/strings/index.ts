/** The app speaks the language of Steam, asked for in the same way as Decky does it.
 *  A language it does not know gets English. */
import { de } from "./de";
import { en, type Strings } from "./en";
import { es } from "./es";
import { fr } from "./fr";
import { pt } from "./pt";
import { zh } from "./zh";

export const LANGUAGES: Record<string, Strings> = { en, es, de, fr, pt, zh };

/** Taiwan and Hong Kong write other characters than the ones we have. */
export function pick(tag: string): Strings {
  const [language] = tag.toLowerCase().split("-");
  return language === "zh" && /hant|tw|hk|mo/i.test(tag) ? en : LANGUAGES[language] ?? en;
}

export const T = pick(navigator.language || "en");
