import { useTranslation } from "react-i18next";
import { GENRES, type Genre } from "../api";

type Props = {
  genre: Genre;
  selected: readonly Genre[];
  onToggle: (genre: Genre, on: boolean) => void;
};

/** Checkbox grid of the genres that can be mixed into the main genre. */
export default function GenreMixGrid({ genre, selected, onToggle }: Props) {
  const { t } = useTranslation();
  return (
    <div className="genre-mix-grid" title={t("genre.mixHint")}>
      {GENRES.filter((g) => g !== genre).map((g) => (
        <label key={g} className="check">
          <input
            type="checkbox"
            checked={selected.includes(g)}
            onChange={(e) => onToggle(g, e.target.checked)}
          />
          {t("genre.mixIn", { genre: t(`genre.${g}`) })}
        </label>
      ))}
    </div>
  );
}
