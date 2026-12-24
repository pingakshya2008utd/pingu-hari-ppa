// Flat-port top for Caliptra's soc_ifc_top. The header is copied from caliptra-rtl (Apache-2.0), with its AXI interfaces expanded.
`include "caliptra_sva.svh"
`include "caliptra_macros.svh"
`include "caliptra_reg_defines.svh"
`include "caliptra_reg_field_defines.svh"

module soc_ifc_wrap 
    import soc_ifc_pkg::*;
    import mbox_pkg::*;
    import soc_ifc_reg_pkg::*;
    import kv_defines_pkg::*;
    import pv_defines_pkg::*;
    import caliptra_prim_mubi_pkg::*;
    #(
     parameter AXI_ADDR_WIDTH = 18
    ,parameter AXI_DATA_WIDTH = 32
    ,parameter AXI_ID_WIDTH   = 32
    ,parameter AXI_USER_WIDTH = 32
    ,parameter AHB_ADDR_WIDTH = 18
    ,parameter AHB_DATA_WIDTH = 32
    ,parameter AXIM_ADDR_WIDTH = 48
    ,parameter AXIM_DATA_WIDTH = 32
    ,parameter AXIM_ID_WIDTH   = 5
    ,parameter AXIM_USER_WIDTH = 32
    ,parameter ICCM_ADDR_WIDTH = 18
    )
    (
    input logic clk,
    input logic clk_cg,
    input logic soc_ifc_clk_cg,
    input logic rdc_clk_cg,

    // Busy indicator and clocks cannot be gated
    output logic busy,

    //SoC boot signals
    input logic cptra_pwrgood,
    input logic cptra_rst_b,

    output logic ready_for_fuses,
    output logic ready_for_mb_processing,
    output logic ready_for_runtime,

    output logic mailbox_data_avail,
    output logic mailbox_flow_done,

    input  logic recovery_data_avail,
    input  logic recovery_image_activated,

    input var security_state_t security_state,

    input logic  [1:0][31:0] generic_input_wires,
    input logic BootFSM_BrkPoint,
    output logic [1:0][31:0] generic_output_wires,

    //SoC AXI Interface
    input logic [AXI_ADDR_WIDTH-1:0] s_axi_w_awaddr,
    input logic [2-1:0] s_axi_w_awburst,
    input logic [2:0] s_axi_w_awsize,
    input logic [7:0] s_axi_w_awlen,
    input logic [AXI_USER_WIDTH-1:0] s_axi_w_awuser,
    input logic [AXI_ID_WIDTH-1:0] s_axi_w_awid,
    input logic  s_axi_w_awlock,
    input logic [3:0] s_axi_w_awcache,
    input logic [2:0] s_axi_w_awprot,
    input logic [3:0] s_axi_w_awqos,
    input logic [3:0] s_axi_w_awregion,
    input logic  s_axi_w_awvalid,
    output logic  s_axi_w_awready,
    input logic [AXI_DATA_WIDTH-1:0] s_axi_w_wdata,
    input logic [AXI_DATA_WIDTH/8-1:0] s_axi_w_wstrb,
    input logic [AXI_USER_WIDTH-1:0] s_axi_w_wuser,
    input logic  s_axi_w_wvalid,
    output logic  s_axi_w_wready,
    input logic  s_axi_w_wlast,
    output logic [2-1:0] s_axi_w_bresp,
    output logic [AXI_ID_WIDTH-1:0] s_axi_w_bid,
    output logic [AXI_USER_WIDTH-1:0] s_axi_w_buser,
    output logic  s_axi_w_bvalid,
    input logic  s_axi_w_bready,
    input logic [AXI_ADDR_WIDTH-1:0] s_axi_r_araddr,
    input logic [2-1:0] s_axi_r_arburst,
    input logic [2:0] s_axi_r_arsize,
    input logic [7:0] s_axi_r_arlen,
    input logic [AXI_USER_WIDTH-1:0] s_axi_r_aruser,
    input logic [AXI_ID_WIDTH-1:0] s_axi_r_arid,
    input logic  s_axi_r_arlock,
    input logic [3:0] s_axi_r_arcache,
    input logic [2:0] s_axi_r_arprot,
    input logic [3:0] s_axi_r_arqos,
    input logic [3:0] s_axi_r_arregion,
    input logic  s_axi_r_arvalid,
    output logic  s_axi_r_arready,
    output logic [AXI_DATA_WIDTH-1:0] s_axi_r_rdata,
    output logic [2-1:0] s_axi_r_rresp,
    output logic [AXI_ID_WIDTH-1:0] s_axi_r_rid,
    output logic [AXI_USER_WIDTH-1:0] s_axi_r_ruser,
    output logic  s_axi_r_rlast,
    output logic  s_axi_r_rvalid,
    input logic  s_axi_r_rready,
    //uC AHB Lite Interface
    input logic [AHB_ADDR_WIDTH-1:0]  haddr_i,
    input logic [AHB_DATA_WIDTH-1:0]  hwdata_i,
    input logic                       hsel_i,
    input logic                       hwrite_i,
    input logic                       hready_i,
    input logic [1:0]                 htrans_i,
    input logic [2:0]                 hsize_i,

    output logic                      hresp_o,
    output logic                      hreadyout_o,
    output logic [AHB_DATA_WIDTH-1:0] hrdata_o,

    // AXI Manager INF
    output logic [AXIM_ADDR_WIDTH-1:0] m_axi_w_awaddr,
    output logic [2-1:0] m_axi_w_awburst,
    output logic [2:0] m_axi_w_awsize,
    output logic [7:0] m_axi_w_awlen,
    output logic [AXIM_USER_WIDTH-1:0] m_axi_w_awuser,
    output logic [AXIM_ID_WIDTH-1:0] m_axi_w_awid,
    output logic  m_axi_w_awlock,
    output logic [3:0] m_axi_w_awcache,
    output logic [2:0] m_axi_w_awprot,
    output logic [3:0] m_axi_w_awqos,
    output logic [3:0] m_axi_w_awregion,
    output logic  m_axi_w_awvalid,
    input logic  m_axi_w_awready,
    output logic [AXIM_DATA_WIDTH-1:0] m_axi_w_wdata,
    output logic [AXIM_DATA_WIDTH/8-1:0] m_axi_w_wstrb,
    output logic [AXIM_USER_WIDTH-1:0] m_axi_w_wuser,
    output logic  m_axi_w_wvalid,
    input logic  m_axi_w_wready,
    output logic  m_axi_w_wlast,
    input logic [2-1:0] m_axi_w_bresp,
    input logic [AXIM_ID_WIDTH-1:0] m_axi_w_bid,
    input logic [AXIM_USER_WIDTH-1:0] m_axi_w_buser,
    input logic  m_axi_w_bvalid,
    output logic  m_axi_w_bready,
    output logic [AXIM_ADDR_WIDTH-1:0] m_axi_r_araddr,
    output logic [2-1:0] m_axi_r_arburst,
    output logic [2:0] m_axi_r_arsize,
    output logic [7:0] m_axi_r_arlen,
    output logic [AXIM_USER_WIDTH-1:0] m_axi_r_aruser,
    output logic [AXIM_ID_WIDTH-1:0] m_axi_r_arid,
    output logic  m_axi_r_arlock,
    output logic [3:0] m_axi_r_arcache,
    output logic [2:0] m_axi_r_arprot,
    output logic [3:0] m_axi_r_arqos,
    output logic [3:0] m_axi_r_arregion,
    output logic  m_axi_r_arvalid,
    input logic  m_axi_r_arready,
    input logic [AXIM_DATA_WIDTH-1:0] m_axi_r_rdata,
    input logic [2-1:0] m_axi_r_rresp,
    input logic [AXIM_ID_WIDTH-1:0] m_axi_r_rid,
    input logic [AXIM_USER_WIDTH-1:0] m_axi_r_ruser,
    input logic  m_axi_r_rlast,
    input logic  m_axi_r_rvalid,
    output logic  m_axi_r_rready,
    //SoC Interrupts
    output logic             cptra_error_fatal,
    output logic             cptra_error_non_fatal,
    output logic             trng_req,

    //uC Interrupts
    output wire              soc_ifc_error_intr,
    output wire              soc_ifc_notif_intr,
    output wire              sha_error_intr,
    output wire              sha_notif_intr,
    output wire              dma_error_intr,
    output wire              dma_notif_intr,
    output wire              timer_intr,

    //SRAM interface
    output cptra_mbox_sram_req_t  mbox_sram_req,
    input  cptra_mbox_sram_resp_t mbox_sram_resp,

    // RV ECC Status Interface
    input rv_ecc_sts_t rv_ecc_sts,

    // Clear KeyVault secrets
    input logic debugUnlock_or_scan_mode_switch,

    //Obfuscated UDS and FE
    input  logic clear_obf_secrets,
    input  logic scan_mode,
    input  logic [`CLP_OBF_KEY_DWORDS-1:0][31:0] cptra_obf_key,
    output logic [`CLP_OBF_KEY_DWORDS-1:0][31:0] cptra_obf_key_reg,
    input  logic                                 cptra_obf_field_entropy_vld,
    input  logic [`CLP_OBF_FE_DWORDS-1 :0][31:0] cptra_obf_field_entropy,
    output logic [`CLP_OBF_FE_DWORDS-1 :0][31:0] obf_field_entropy,
    input  logic                                 cptra_obf_uds_seed_vld,
    input  logic [`CLP_OBF_UDS_DWORDS-1:0][31:0] cptra_obf_uds_seed,
    output logic [`CLP_OBF_UDS_DWORDS-1:0][31:0] obf_uds_seed,
    output logic [OCP_LOCK_HEK_NUM_DWORDS-1:0][31:0] obf_hek_seed,


    input logic aes_input_ready,
    input logic aes_output_valid,
    input logic aes_status_idle,
    output logic aes_req_dv,
    input  logic aes_req_hold,
    output soc_ifc_req_t aes_req_data,
    input logic [SOC_IFC_DATA_W-1:0] aes_rdata,
    input logic aes_error, 

    // kv interface
    output kv_read_t    kv_read,
    input  kv_rd_resp_t kv_rd_resp,

    // DCLS enable strap, captured after each noncore reset
    input  logic         dcls_en,

    // Subsystem mode straps
    input logic [63:0] strap_ss_caliptra_base_addr,
    input logic [63:0] strap_ss_mci_base_addr,
    input logic [63:0] strap_ss_recovery_ifc_base_addr,
    input logic [63:0] strap_ss_external_staging_area_base_addr,
    input logic [63:0] strap_ss_otp_fc_base_addr,
    input logic [63:0] strap_ss_uds_seed_base_addr,
    input logic [63:0] strap_ss_key_release_base_addr,
    input logic [15:0] strap_ss_key_release_key_size,
    input logic [31:0] strap_ss_prod_debug_unlock_auth_pk_hash_reg_bank_offset,
    input logic [31:0] strap_ss_num_of_prod_debug_unlock_auth_pk_hashes,
    input logic [31:0] strap_ss_strap_generic_0,
    input logic [31:0] strap_ss_strap_generic_1,
    input logic [31:0] strap_ss_strap_generic_2,
    input logic [31:0] strap_ss_strap_generic_3,
    input logic [31:0] strap_ss_caliptra_dma_axi_user,
    input logic        ss_debug_intent,
    output logic       cptra_ss_debug_intent,

    // Subsystem mode debug outputs
    output logic        ss_dbg_manuf_enable,
    output logic [63:0] ss_soc_dbg_unlock_level,

    // Subsystem mode firmware execution control
    output logic [127:0] ss_generic_fw_exec_ctrl,

    // Subsystem mode OCP LOCK status
    input  logic         ss_ocp_lock_en,
    output logic         ss_ocp_lock_in_progress,
    output logic [15:0]  ss_key_release_key_size,

    // Dual iTRNG enable strap: reflected in CPTRA_HW_CONFIG.dual_iTRNG_en and
    // exported (dual_itrng_en_o) to drive the entropy combiner's combine_en.
    input  logic         dual_itrng_en,
    output logic         dual_itrng_en_o,

    // Stable owner key enable (subsystem_mode & SS_FW_FEATURE_CFG.STABLE_OWNER_KEY_EN & !ocp_lock)
    output logic         stable_owner_key_en,

    // NMI Vector 
    output logic [31:0] nmi_vector,
    output logic nmi_intr,

    // DCLS Control
    output logic [3:0] dcls_disable_corruption_detection,

    // Trace Control (0 = main core, 1 = shadow core)
    output logic trace_shadow_core_sel,

    // ICCM Lock
    output logic iccm_lock,
    input  logic iccm_axs_blocked,

    // ICCM hash mode
    input  logic        iccm_hash_dv,
    input  logic [31:0] iccm_hash_data,
    output pv_write_t   pv_write,
    output logic        iccm_unlock_o,
    // ICCM PCR extend
    output pv_read_t    pv_read,
    input  pv_rd_resp_t pv_rd_resp,

    // ICCM Region Registers for Boot Flow Monitor
    output logic [ICCM_ADDR_WIDTH-1:0] iccm_fmc_start_addr,
    output logic [ICCM_ADDR_WIDTH-1:0] iccm_fmc_end_addr,
    output logic [ICCM_ADDR_WIDTH-1:0] iccm_rt_start_addr,
    output logic [ICCM_ADDR_WIDTH-1:0] iccm_rt_end_addr,
    output logic        iccm_region_lock,

    // CSR HMAC Key Lock
    output logic        csr_hmac_key_lock,

    //Other blocks reset
    output logic cptra_noncore_rst_b,
    //uC reset
    output logic cptra_uc_rst_b,
    // Hardware reset context for cold-boot-only key clearing
    output logic cold_boot,
    //Clock gating
    output logic clk_gating_en,
    output logic rdc_clk_dis,
    output logic fw_update_rst_window,

    input cptra_hw_fatal_error_t cptra_hw_fatal_errors,

    //caliptra uncore jtag ports
    input  logic                            cptra_uncore_dmi_reg_en,
    input  logic                            cptra_uncore_dmi_reg_wr_en,
    output logic [31:0]                     cptra_uncore_dmi_reg_rdata,
    input  logic [6:0]                      cptra_uncore_dmi_reg_addr,
    input  logic [31:0]                     cptra_uncore_dmi_reg_wdata 
);
  axi_if #(.AW(AXI_ADDR_WIDTH), .DW(AXI_DATA_WIDTH), .IW(AXI_ID_WIDTH), .UW(AXI_USER_WIDTH)) s_axi_w_if (.clk(clk), .rst_n(cptra_rst_b));
  assign s_axi_w_if.awaddr = s_axi_w_awaddr;
  assign s_axi_w_if.awburst = s_axi_w_awburst;
  assign s_axi_w_if.awsize = s_axi_w_awsize;
  assign s_axi_w_if.awlen = s_axi_w_awlen;
  assign s_axi_w_if.awuser = s_axi_w_awuser;
  assign s_axi_w_if.awid = s_axi_w_awid;
  assign s_axi_w_if.awlock = s_axi_w_awlock;
  assign s_axi_w_if.awcache = s_axi_w_awcache;
  assign s_axi_w_if.awprot = s_axi_w_awprot;
  assign s_axi_w_if.awqos = s_axi_w_awqos;
  assign s_axi_w_if.awregion = s_axi_w_awregion;
  assign s_axi_w_if.awvalid = s_axi_w_awvalid;
  assign s_axi_w_awready = s_axi_w_if.awready;
  assign s_axi_w_if.wdata = s_axi_w_wdata;
  assign s_axi_w_if.wstrb = s_axi_w_wstrb;
  assign s_axi_w_if.wuser = s_axi_w_wuser;
  assign s_axi_w_if.wvalid = s_axi_w_wvalid;
  assign s_axi_w_wready = s_axi_w_if.wready;
  assign s_axi_w_if.wlast = s_axi_w_wlast;
  assign s_axi_w_bresp = s_axi_w_if.bresp;
  assign s_axi_w_bid = s_axi_w_if.bid;
  assign s_axi_w_buser = s_axi_w_if.buser;
  assign s_axi_w_bvalid = s_axi_w_if.bvalid;
  assign s_axi_w_if.bready = s_axi_w_bready;
  axi_if #(.AW(AXI_ADDR_WIDTH), .DW(AXI_DATA_WIDTH), .IW(AXI_ID_WIDTH), .UW(AXI_USER_WIDTH)) s_axi_r_if (.clk(clk), .rst_n(cptra_rst_b));
  assign s_axi_r_if.araddr = s_axi_r_araddr;
  assign s_axi_r_if.arburst = s_axi_r_arburst;
  assign s_axi_r_if.arsize = s_axi_r_arsize;
  assign s_axi_r_if.arlen = s_axi_r_arlen;
  assign s_axi_r_if.aruser = s_axi_r_aruser;
  assign s_axi_r_if.arid = s_axi_r_arid;
  assign s_axi_r_if.arlock = s_axi_r_arlock;
  assign s_axi_r_if.arcache = s_axi_r_arcache;
  assign s_axi_r_if.arprot = s_axi_r_arprot;
  assign s_axi_r_if.arqos = s_axi_r_arqos;
  assign s_axi_r_if.arregion = s_axi_r_arregion;
  assign s_axi_r_if.arvalid = s_axi_r_arvalid;
  assign s_axi_r_arready = s_axi_r_if.arready;
  assign s_axi_r_rdata = s_axi_r_if.rdata;
  assign s_axi_r_rresp = s_axi_r_if.rresp;
  assign s_axi_r_rid = s_axi_r_if.rid;
  assign s_axi_r_ruser = s_axi_r_if.ruser;
  assign s_axi_r_rlast = s_axi_r_if.rlast;
  assign s_axi_r_rvalid = s_axi_r_if.rvalid;
  assign s_axi_r_if.rready = s_axi_r_rready;
  axi_if #(.AW(AXIM_ADDR_WIDTH), .DW(AXIM_DATA_WIDTH), .IW(AXIM_ID_WIDTH), .UW(AXIM_USER_WIDTH)) m_axi_w_if (.clk(clk), .rst_n(cptra_rst_b));
  assign m_axi_w_awaddr = m_axi_w_if.awaddr;
  assign m_axi_w_awburst = m_axi_w_if.awburst;
  assign m_axi_w_awsize = m_axi_w_if.awsize;
  assign m_axi_w_awlen = m_axi_w_if.awlen;
  assign m_axi_w_awuser = m_axi_w_if.awuser;
  assign m_axi_w_awid = m_axi_w_if.awid;
  assign m_axi_w_awlock = m_axi_w_if.awlock;
  assign m_axi_w_awcache = m_axi_w_if.awcache;
  assign m_axi_w_awprot = m_axi_w_if.awprot;
  assign m_axi_w_awqos = m_axi_w_if.awqos;
  assign m_axi_w_awregion = m_axi_w_if.awregion;
  assign m_axi_w_awvalid = m_axi_w_if.awvalid;
  assign m_axi_w_if.awready = m_axi_w_awready;
  assign m_axi_w_wdata = m_axi_w_if.wdata;
  assign m_axi_w_wstrb = m_axi_w_if.wstrb;
  assign m_axi_w_wuser = m_axi_w_if.wuser;
  assign m_axi_w_wvalid = m_axi_w_if.wvalid;
  assign m_axi_w_if.wready = m_axi_w_wready;
  assign m_axi_w_wlast = m_axi_w_if.wlast;
  assign m_axi_w_if.bresp = m_axi_w_bresp;
  assign m_axi_w_if.bid = m_axi_w_bid;
  assign m_axi_w_if.buser = m_axi_w_buser;
  assign m_axi_w_if.bvalid = m_axi_w_bvalid;
  assign m_axi_w_bready = m_axi_w_if.bready;
  axi_if #(.AW(AXIM_ADDR_WIDTH), .DW(AXIM_DATA_WIDTH), .IW(AXIM_ID_WIDTH), .UW(AXIM_USER_WIDTH)) m_axi_r_if (.clk(clk), .rst_n(cptra_rst_b));
  assign m_axi_r_araddr = m_axi_r_if.araddr;
  assign m_axi_r_arburst = m_axi_r_if.arburst;
  assign m_axi_r_arsize = m_axi_r_if.arsize;
  assign m_axi_r_arlen = m_axi_r_if.arlen;
  assign m_axi_r_aruser = m_axi_r_if.aruser;
  assign m_axi_r_arid = m_axi_r_if.arid;
  assign m_axi_r_arlock = m_axi_r_if.arlock;
  assign m_axi_r_arcache = m_axi_r_if.arcache;
  assign m_axi_r_arprot = m_axi_r_if.arprot;
  assign m_axi_r_arqos = m_axi_r_if.arqos;
  assign m_axi_r_arregion = m_axi_r_if.arregion;
  assign m_axi_r_arvalid = m_axi_r_if.arvalid;
  assign m_axi_r_if.arready = m_axi_r_arready;
  assign m_axi_r_if.rdata = m_axi_r_rdata;
  assign m_axi_r_if.rresp = m_axi_r_rresp;
  assign m_axi_r_if.rid = m_axi_r_rid;
  assign m_axi_r_if.ruser = m_axi_r_ruser;
  assign m_axi_r_if.rlast = m_axi_r_rlast;
  assign m_axi_r_if.rvalid = m_axi_r_rvalid;
  assign m_axi_r_rready = m_axi_r_if.rready;
  soc_ifc_top #(.AXI_ADDR_WIDTH(AXI_ADDR_WIDTH), .AXI_DATA_WIDTH(AXI_DATA_WIDTH), .AXI_ID_WIDTH(AXI_ID_WIDTH), .AXI_USER_WIDTH(AXI_USER_WIDTH), .AHB_ADDR_WIDTH(AHB_ADDR_WIDTH), .AHB_DATA_WIDTH(AHB_DATA_WIDTH), .AXIM_ADDR_WIDTH(AXIM_ADDR_WIDTH), .AXIM_DATA_WIDTH(AXIM_DATA_WIDTH), .AXIM_ID_WIDTH(AXIM_ID_WIDTH), .AXIM_USER_WIDTH(AXIM_USER_WIDTH), .ICCM_ADDR_WIDTH(ICCM_ADDR_WIDTH)) i_soc_ifc (.*);
endmodule
