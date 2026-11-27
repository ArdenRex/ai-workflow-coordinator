import { PAGE_HELP } from "../language";

export default function PageHelp({ id }) {
  return PAGE_HELP[id] ? <p className="hint" style={{ margin: "4px 0 12px" }}>{PAGE_HELP[id]}</p> : null;
}
