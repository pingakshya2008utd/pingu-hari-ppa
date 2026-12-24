// Flat-port top for RedMulE, in the 8x8 configuration of its own testbench (target/sim/src/redmule_tb.sv).
module redmule_wrap
  import hci_package::*;
#(
  parameter int unsigned Height = 8,
  parameter int unsigned Width = 8,
  parameter int unsigned NumPipeRegs = 1,
  localparam int unsigned DataW = Height * (NumPipeRegs + 1) * 16,
  localparam int unsigned DW = DataW + 32,
  localparam int unsigned ID = 4
) (
  input  logic clk_i, rst_ni, test_mode_i, sync_i,
  output logic busy_o, evt_o, sync_o,
  output logic tcdm_req_o, tcdm_wen_o, tcdm_r_ready_o,
  output logic [31:0] tcdm_add_o,
  output logic [DW-1:0] tcdm_data_o,
  output logic [DW/8-1:0] tcdm_be_o,
  input  logic tcdm_gnt_i, tcdm_r_valid_i, tcdm_r_opc_i,
  input  logic [DW-1:0] tcdm_r_data_i,
  input  logic periph_req_i, periph_wen_i,
  input  logic [31:0] periph_add_i, periph_data_i,
  input  logic [3:0] periph_be_i,
  input  logic [ID-1:0] periph_id_i,
  output logic periph_gnt_o, periph_r_valid_o,
  output logic [31:0] periph_r_data_o,
  output logic [ID-1:0] periph_r_id_o
);
  localparam hci_size_parameter_t Size = '{DW: DW, AW: DEFAULT_AW, BW: DEFAULT_BW, UW: DEFAULT_UW, IW: DEFAULT_IW, EW: DEFAULT_EW, EHW: DEFAULT_EHW, FD: DEFAULT_FD};
  hci_core_intf #(.DW(DW)) tcdm (.clk(clk_i));
  hwpe_ctrl_intf_periph #(.ID_WIDTH(ID)) periph (.clk(clk_i));

  assign tcdm_req_o = tcdm.req;
  assign tcdm_wen_o = tcdm.wen;
  assign tcdm_r_ready_o = tcdm.r_ready;
  assign tcdm_add_o = tcdm.add;
  assign tcdm_data_o = tcdm.data;
  assign tcdm_be_o = tcdm.be;
  assign tcdm.gnt = tcdm_gnt_i;
  assign tcdm.r_valid = tcdm_r_valid_i;
  assign tcdm.r_opc = tcdm_r_opc_i;
  assign tcdm.r_data = tcdm_r_data_i;
  assign tcdm.r_user = '0;
  assign tcdm.r_id = '0;
  assign tcdm.r_ecc = '0;
  assign tcdm.egnt = '0;
  assign tcdm.r_evalid = '0;
  assign periph.req = periph_req_i;
  assign periph.wen = periph_wen_i;
  assign periph.add = periph_add_i;
  assign periph.data = periph_data_i;
  assign periph.be = periph_be_i;
  assign periph.id = periph_id_i;
  assign periph_gnt_o = periph.gnt;
  assign periph_r_valid_o = periph.r_valid;
  assign periph_r_data_o = periph.r_data;
  assign periph_r_id_o = periph.r_id;

  redmule_mm_wrap #(.DataW(DataW), .MisalignedAccessSupport(1), .Height(Height), .Width(Width), .NumPipeRegs(NumPipeRegs), .HCI_SIZE_tcdm(Size)) i_redmule (
    .clk_i, .rst_ni, .test_mode_i, .busy_o, .evt_o, .sync_o, .sync_i, .tcdm(tcdm), .target(periph)
  );
endmodule
