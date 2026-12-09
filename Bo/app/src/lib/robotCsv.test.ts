import { parseRobotCsv, writeRobotCsv } from "./robotCsv";
import { houseA, houseB } from "../test/sample";

describe("parseRobotCsv", () => {
  it("reads the pipeline's house file without errors", () => {
    const r = parseRobotCsv(houseB());
    expect(r.errors).toEqual([]);
    expect(r.rows.length).toBe(516);
    expect(r.rows[0]).toMatchObject({ kind: "travel", z: 20, nz: -1, t: null, line: 2 });
    expect(r.rows[1]).toMatchObject({ kind: "draw", stroke: 0, i: 0, t: 0 });
  });

  it("reads the path-only (A) file too", () => {
    expect(parseRobotCsv(houseA()).errors).toEqual([]);
  });

  it("round-trips through writeRobotCsv", () => {
    const a = parseRobotCsv(houseB());
    const b = parseRobotCsv(writeRobotCsv(a.rows));
    expect(b.errors).toEqual([]);
    const noLine = (rs: typeof a.rows) => rs.map((r) => ({ ...r, line: 0 }));
    expect(noLine(b.rows)).toEqual(noLine(a.rows));
  });

  it("rejects a wrong header", () => {
    expect(parseRobotCsv("a,b,c\n1,2,3").errors[0]?.line).toBe(1);
  });

  it("reports bad rows with their line numbers", () => {
    const csv = [
      "stroke,i,kind,x,y,z,nx,ny,nz,speed_mm_s,t_s",
      "0,0,draw,1,2,-1,0,0,-1,100,0",
      "0,1,scribble,1,2,-1,0,0,-1,100,0.1",
      "0,2,draw,1,2,-1,0,0,1,100,0.2",
      "0,3,draw,1,2,-1,0.5,0,-0.5,100,0.3",
      "0,4,draw,1,2,-1,0,0,-1,100,",
      "0,5,draw,abc,2,-1,0,0,-1,100,0.5",
    ].join("\n");
    const r = parseRobotCsv(csv);
    expect(r.rows).toHaveLength(1);
    expect(r.errors.map((e) => e.line)).toEqual([3, 4, 5, 6, 7]);
  });

  it("warns when a draw row does not touch the board", () => {
    const r = parseRobotCsv("stroke,i,kind,x,y,z,nx,ny,nz,speed_mm_s,t_s\n0,0,draw,0,0,1.5,0,0,-1,80,0");
    expect(r.errors).toEqual([]);
    expect(r.warnings).toHaveLength(1);
  });
});
