import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import type { LocationOut } from "../api/types";
import { LocationDetail, LocationForm, LocationListItem } from "../components/LocationPanel";
import { prefillFromParams } from "../pages/RunsPage";
import { boundsOf, locationState, newRunLink } from "../utils/map";

const LOC: LocationOut = {
  id: "loc_1",
  name: "Ngã tư Kim Mã",
  address: "Kim Mã, Ba Đình",
  description: "",
  latitude: 21.0316,
  longitude: 105.8225,
  scenario: "4way",
  camera_id: "cam_1",
  camera_name: "Cam Kim Mã",
  camera_running: false,
  active_run_id: null,
  active_run_status: null,
  created_at: "2026-12-06T00:00:00Z",
};

const detail = (location: LocationOut, canOperate = true, extra: Partial<Parameters<typeof LocationDetail>[0]> = {}) =>
  render(
    <MemoryRouter>
      <LocationDetail location={location} canOperate={canOperate} canAdmin={false}
        onEdit={() => {}} onDelete={() => {}} {...extra} />
    </MemoryRouter>,
  );

describe("map utils", () => {
  it("derives the marker state", () => {
    expect(locationState(LOC)).toBe("idle");
    expect(locationState({ ...LOC, camera_running: true })).toBe("camera");
    expect(locationState({ ...LOC, camera_running: true, active_run_id: "run_1" })).toBe("running");
  });
  it("computes bounds", () => {
    expect(boundsOf([])).toBeNull();
    expect(boundsOf([LOC, { latitude: 21.0, longitude: 105.9 }])).toEqual([[21.0, 105.8225], [21.0316, 105.9]]);
  });
  it("links to a pre-filled new run and reads it back", () => {
    const link = newRunLink(LOC);
    expect(link).toBe("/runs?new=1&scenario=4way&camera=cam_1");
    expect(prefillFromParams(new URLSearchParams(link.split("?")[1]))).toEqual({ scenario: "4way", camera_id: "cam_1" });
    expect(prefillFromParams(new URLSearchParams("scenario=bad"))).toEqual({ scenario: "4way", camera_id: null });
  });
});

describe("location detail", () => {
  it("offers to start a run when nothing is active", () => {
    detail(LOC);
    expect(screen.getByText("Tạo lần chạy tại đây").getAttribute("href")).toBe("/runs?new=1&scenario=4way&camera=cam_1");
    expect(screen.queryByText("Giám sát trực tiếp")).toBeNull();
  });
  it("shows the live camera and links to monitoring during an active run", () => {
    detail({ ...LOC, camera_running: true, active_run_id: "run_9", active_run_status: "running" });
    expect(screen.getByText("Giám sát trực tiếp").getAttribute("href")).toBe("/?run=run_9");
    expect(screen.getByAltText("Camera")).toBeInTheDocument();
    expect(screen.getByText("● TRỰC TIẾP")).toBeInTheDocument();
    expect(screen.queryByText("Tạo lần chạy tại đây")).toBeNull();
  });
  it("reports camera start-up and failures with a retry", () => {
    const retry = vi.fn();
    const { unmount } = detail(LOC, true, { cameraStarting: true });
    expect(screen.getByText(/Đang bật camera/)).toBeInTheDocument();
    unmount();
    detail(LOC, true, { cameraError: "boom", onRetryCamera: retry });
    fireEvent.click(screen.getByText("Thử lại"));
    expect(retry).toHaveBeenCalled();
  });
  it("hides control buttons from viewers", () => {
    detail({ ...LOC, camera_id: null, camera_name: null }, false);
    expect(screen.getByText("Chưa gắn camera cho địa điểm này.")).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("location list", () => {
  it("shows a live thumbnail only when the camera is running", () => {
    const onClick = vi.fn();
    const { rerender } = render(<LocationListItem location={LOC} tick={1} onClick={onClick} />);
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByTitle("Camera đang tắt")).toBeInTheDocument();
    rerender(<LocationListItem location={{ ...LOC, camera_running: true }} tick={2} onClick={onClick} />);
    expect(screen.getByAltText("Camera Ngã tư Kim Mã").getAttribute("src")).toContain("/api/cameras/cam_1/snapshot.jpg?v=2");
    fireEvent.click(screen.getByText("Ngã tư Kim Mã"));
    expect(onClick).toHaveBeenCalled();
  });
});

describe("location form", () => {
  it("submits the page-owned position and only cameras of the chosen scenario", () => {
    const onSubmit = vi.fn();
    const cameras = [
      { id: "cam_4", name: "Cam 4", scenario: "4way", source_type: "mock" },
      { id: "cam_3", name: "Cam 3", scenario: "3way", source_type: "mock" },
    ] as never;
    render(
      <LocationForm initial={{ name: "", address: "", description: "", scenario: "4way", camera_id: null }}
        position={{ latitude: 10.77, longitude: 106.7 }} onPositionChange={() => {}} cameras={cameras}
        submitLabel="Thêm" onSubmit={onSubmit} onCancel={() => {}} />,
    );
    expect(screen.queryByText("Cam 3 (mock)")).toBeNull();
    fireEvent.change(screen.getByLabelText("Tên địa điểm"), { target: { value: "Ngã tư Hàng Xanh" } });
    fireEvent.change(screen.getByLabelText("Camera"), { target: { value: "cam_4" } });
    fireEvent.click(screen.getByText("Thêm"));
    expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({
      name: "Ngã tư Hàng Xanh", latitude: 10.77, longitude: 106.7, scenario: "4way", camera_id: "cam_4",
    }));
  });
});
