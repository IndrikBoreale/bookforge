import { useTranslation } from "react-i18next";
import { GENRE_GROUPS } from "../api";

/** The genres as grouped `<option>`s for a genre `<select>`. */
export default function GenreOptions() {
  const { t } = useTranslation();
  return (
    <>
      {Object.entries(GENRE_GROUPS).map(([group, genres]) => (
        <optgroup key={group} label={t(`genre.group.${group}`)}>
          {genres.map((g) => (
            <option key={g} value={g}>
              {t(`genre.${g}`)}
            </option>
          ))}
        </optgroup>
      ))}
    </>
  );
}
