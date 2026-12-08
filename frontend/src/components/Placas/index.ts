/** Las placas para redes (ADR 0012): componentes de React a tamaño real que se pasan a
 * PNG en el navegador y se comparten o se descargan. Para armar una placa nueva:
 * un componente que devuelve un `PlacaCanvas` con su protagonista adentro, y un
 * `SharePlacaButton` que lo dibuja en cada formato (ver `ResultPlaca.tsx`). */
export { FitText } from "./FitText"
export {
  PLACA_COLORS,
  PLACA_FONT,
  PLACA_FORMAT_KEYS,
  PLACA_FORMATS,
  PLACA_PADDING_X,
  type PlacaFormat,
} from "./formats"
export { imageToDataUrl, type PlacaImage, usePlacaImages } from "./images"
export { LeadersPlaca, LeadersPlacaButton } from "./LeadersPlaca"
export {
  BasyssWordmark,
  PLACA_HOST,
  PlacaCanvas,
  PlacaCrest,
  PlacaFooter,
  type PlacaSponsor,
  PlacaSponsorBand,
  placaTeamColor,
} from "./PlacaCanvas"
export { PlayerLinePlaca, PlayerLinePlacaButton } from "./PlayerLinePlaca"
export { PublicMvpPlaca, PublicMvpPlacaButton } from "./PublicMvpPlaca"
export { ResultPlaca, ResultPlacaButton } from "./ResultPlaca"
export { RoundAwardsPlaca, RoundAwardsPlacaButton } from "./RoundAwardsPlaca"
export { RoundPreviewPlaca, RoundPreviewPlacaButton } from "./RoundPreviewPlaca"
export {
  canSharePlaca,
  downloadPlaca,
  placaFileName,
  placaToPng,
  sharePlaca,
} from "./render"
export {
  SeasonSummaryPlaca,
  SeasonSummaryPlacaButton,
} from "./SeasonSummaryPlaca"
export { SharePlacaButton } from "./SharePlacaButton"
export { TablePlaca, TablePlacaButton } from "./TablePlaca"
