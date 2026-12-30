import { render } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

export function renderWithRouter(
  ui,
  { route = "/", path = null, ...renderOptions } = {},
) {
  const element = path ? (
    <Routes>
      <Route path={path} element={ui} />
    </Routes>
  ) : (
    ui
  );

  return render(
    <MemoryRouter initialEntries={[route]}>{element}</MemoryRouter>,
    renderOptions,
  );
}
