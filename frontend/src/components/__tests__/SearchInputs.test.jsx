import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import api from "../../services/api";
import PlayerSearch from "../PlayerSearch";
import TeamSearch from "../TeamSearch";
import {
  createAxiosError,
  createCancelError,
  createDeferred,
} from "../../test/fixtures";

describe("PlayerSearch and TeamSearch", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  describe("PlayerSearch", () => {
    it("skips queries shorter than 2 trimmed chars and debounces requests by 300ms", async () => {
      vi.useFakeTimers();
      const getSpy = vi.spyOn(api, "get").mockResolvedValue({
        data: [{ player_id: "ba607b88", player_name: "V Kohli" }],
      });

      render(<PlayerSearch onSelect={vi.fn()} />);
      const input = screen.getByPlaceholderText("Search player...");

      fireEvent.change(input, { target: { value: " V " } });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(400);
      });
      expect(getSpy).not.toHaveBeenCalled();

      fireEvent.change(input, { target: { value: "ko" } });
      fireEvent.change(input, { target: { value: "kohli" } });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(299);
      });
      expect(getSpy).not.toHaveBeenCalled();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(1);
      });
      expect(getSpy).toHaveBeenCalledTimes(1);
      expect(getSpy).toHaveBeenCalledWith(
        "/players/search",
        expect.objectContaining({
          params: { q: "kohli" },
          signal: expect.any(AbortSignal),
        }),
      );
      expect(screen.getByRole("button", { name: "V Kohli" })).toBeInTheDocument();
    });

    it("ignores out-of-order responses even when mock ignores AbortSignal", async () => {
      vi.useFakeTimers();
      const first = createDeferred();
      const second = createDeferred();
      let calls = 0;

      vi.spyOn(api, "get").mockImplementation(() => {
        calls += 1;
        return calls === 1 ? first.promise : second.promise;
      });

      render(<PlayerSearch onSelect={vi.fn()} />);
      const input = screen.getByPlaceholderText("Search player...");

      fireEvent.change(input, { target: { value: "koh" } });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(300);
      });

      fireEvent.change(input, { target: { value: "roh" } });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(300);
      });

      await act(async () => {
        second.resolve({
          data: [{ player_id: "rg000001", player_name: "RG Sharma" }],
        });
      });
      expect(screen.getByRole("button", { name: "RG Sharma" })).toBeInTheDocument();

      await act(async () => {
        first.resolve({
          data: [{ player_id: "ba607b88", player_name: "V Kohli" }],
        });
      });
      expect(screen.getByRole("button", { name: "RG Sharma" })).toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "V Kohli" }),
      ).not.toBeInTheDocument();
    });

    it("selects a player, rejects malformed items, displays API errors, and stays quiet on cancel", async () => {
      const user = userEvent.setup();
      const onSelect = vi.fn();
      const getSpy = vi.spyOn(api, "get").mockResolvedValueOnce({
        data: [{ player_id: "ba607b88", player_name: "V Kohli" }],
      });

      render(<PlayerSearch onSelect={onSelect} />);
      const input = screen.getByPlaceholderText("Search player...");

      await user.type(input, "kohli");
      const option = await screen.findByRole("button", { name: "V Kohli" });
      await user.click(option);
      expect(onSelect).toHaveBeenCalledWith("ba607b88");
      expect(input).toHaveValue("V Kohli");

      // Wait briefly to absorb the existing re-fetch defect cleanly under mocked spy
      getSpy.mockResolvedValueOnce({ data: [{ player_id: "", player_name: "Bad" }] });
      fireEvent.change(input, { target: { value: "bad" } });
      expect(
        await screen.findByText("Unable to load data. Please try again."),
      ).toBeInTheDocument();

      getSpy.mockRejectedValueOnce(createAxiosError(503));
      fireEvent.change(input, { target: { value: "err" } });
      expect(
        await screen.findByText(
          "Service temporarily unavailable. Please try again shortly.",
        ),
      ).toBeInTheDocument();

      getSpy.mockRejectedValueOnce(createCancelError());
      fireEvent.change(input, { target: { value: "can" } });
      await act(async () => {
        await new Promise((r) => setTimeout(r, 350));
      });
      expect(
        screen.queryByText(/Connection error|Unable to load|temporarily unavailable/),
      ).not.toBeInTheDocument();
    });

    it.todo("known defect: selecting a player re-triggers search 300ms later and re-opens dropdown");
    it.todo("known defect: editing or clearing input after selection does not clear parent player_id");
    it.todo("known defect: missing ARIA combobox/listbox roles and keyboard navigation");
  });

  describe("TeamSearch", () => {
    it("debounces search, ignores out-of-order responses, selects team, and handles errors", async () => {
      vi.useFakeTimers();
      const first = createDeferred();
      const second = createDeferred();
      let calls = 0;

      const getSpy = vi.spyOn(api, "get").mockImplementation(() => {
        calls += 1;
        if (calls === 1) return first.promise;
        if (calls === 2) return second.promise;
        return Promise.reject(createAxiosError(422));
      });

      const onSelect = vi.fn();
      render(<TeamSearch onSelect={onSelect} />);
      const input = screen.getByPlaceholderText("Search team...");

      fireEvent.change(input, { target: { value: "mu" } });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(300);
      });

      fireEvent.change(input, { target: { value: "ro" } });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(300);
      });

      await act(async () => {
        second.resolve({ data: [{ team_name: "Royal Challengers Bengaluru" }] });
      });
      await act(async () => {
        first.resolve({ data: [{ team_name: "Mumbai Indians" }] });
      });

      expect(
        screen.getByRole("button", { name: "Royal Challengers Bengaluru" }),
      ).toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Mumbai Indians" }),
      ).not.toBeInTheDocument();

      fireEvent.click(
        screen.getByRole("button", { name: "Royal Challengers Bengaluru" }),
      );
      expect(onSelect).toHaveBeenCalledWith("Royal Challengers Bengaluru");

      fireEvent.change(input, { target: { value: "bad%" } });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(300);
      });
      expect(getSpy).toHaveBeenLastCalledWith(
        "/teams/search",
        expect.objectContaining({
          params: { q: "bad%" },
          signal: expect.any(AbortSignal),
        }),
      );
      expect(
        screen.getByText("Invalid request. Please check your input and try again."),
      ).toBeInTheDocument();
    });

    it("aborts in-flight request on unmount", async () => {
      vi.useFakeTimers();
      let capturedSignal;
      vi.spyOn(api, "get").mockImplementation((_url, config) => {
        capturedSignal = config.signal;
        return createDeferred().promise;
      });

      const { unmount } = render(<TeamSearch onSelect={vi.fn()} />);
      fireEvent.change(screen.getByPlaceholderText("Search team..."), {
        target: { value: "ch" },
      });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(300);
      });

      expect(capturedSignal.aborted).toBe(false);
      unmount();
      expect(capturedSignal.aborted).toBe(true);
    });
  });
});
