// Isolated six-reader worker. Only opening, parsing and collecting fields are timed.
#include "engines.h"
#include "stats_math.h"
#include "support/pathutil.h"
#include "support/sha256.h"
#include <windows.h>
#include <psapi.h>
#include <chrono>
#include <cmath>
#include <iostream>
#include <set>
using namespace statflow;
using namespace std;
using Clock=chrono::steady_clock;
using Row=vector<string>;
static double peak(HANDLE h){
 PROCESS_MEMORY_COUNTERS c{};
 return h && GetProcessMemoryInfo(h,&c,sizeof(c)) ? c.PeakWorkingSetSize/1000000.0 : 0;
}
static void need(bool ok,const string& msg){if(!ok) throw runtime_error(msg);}
static string rowJson(const Row& r){
 string out="[";
 for(auto &v:r){if(out.size()>1)out+=',';out+=Json::string(v).dump();}
 return out+"]";
}
static Json summary(const vector<Row>& rows){
 Json a=Json::array();
 for(size_t j=0;j<rows[0].size();j++){
  Welford w;bool numeric=true;long long blank=0;
  for(size_t i=1;i<rows.size();i++){
   auto &v=rows[i][j];if(v.empty()){blank++;continue;}
   double d;if(!parse_strict_double_text(v,d)||!isfinite(d))numeric=false;else w.add(d);
  }
  Json col=Json::object();col.set("blank",Json::integer(blank));
  if(numeric&&w.count()&&isfinite(w.mean()))col.set("mean",Json::number(w.mean()));
  if(numeric&&w.count()>1&&isfinite(w.sample_sd()))col.set("sd",Json::number(w.sample_sd()));
  a.push(col);
 }
 return a;
}
int main(int argc,char**av){
 Json out=Json::object();HANDLE child=nullptr;
 try{
  need(argc==6,"参数不完整");
  string e=av[1],config;
  int t=stoi(av[2]),mb=stoi(av[3]),chunk=stoi(av[4]);
  need(t>=1&&t<=8&&mb>=1&&mb<=64&&chunk>=100&&chunk<=100000,"配置越界");
  if(e=="C")config="C_par"+to_string(t)+"_buf"+to_string(mb)+"m_csvparser_v5.10.1";
  if(e=="F")config="F_pandas3.0.1_c"+to_string(chunk)+"_v2";
  ResolvedConfig cfg;ReadIssue issue;
  if(!resolve_engine_config(e,config,cfg,issue))throw runtime_error(issue.message);
  ReaderOptions opt;opt.python_exe=resolve_python_executable();opt.worker_script=resolve_worker_script();
  auto reader=create_reader(cfg,opt,issue);need(bool(reader),"读取引擎不可用");
  vector<Row> rows(1);bool eof=false;
  auto begin=Clock::now();
  if(!reader->open("input.csv",rows.front(),issue))throw runtime_error(issue.message);
  auto pid=reader->call_evidence().get_int("child_pid",-1);
  if(pid>0)child=OpenProcess(PROCESS_QUERY_INFORMATION|PROCESS_VM_READ,FALSE,(DWORD)pid);
  auto width=rows.front().size();need(width>0&&width<=512,"表头需要 1 到 512 列");
  while(!eof){
   vector<Row> batch;
   if(!reader->read_batch(1000,batch,eof,issue))throw runtime_error(issue.message);
   for(auto &r:batch){need(r.size()==width,"表格列数不一致");rows.emplace_back(move(r));}
   need(rows.size()<=50001&&width*rows.size()<=2000000,"工作台支持 5 万行、200 万个单元格以内");
  }
  auto end=Clock::now();double host=peak(GetCurrentProcess()),py=peak(child);
  out.set("ms",Json::number(chrono::duration<double,milli>(end-begin).count()));
  out.set("host",Json::number(host));out.set("child",Json::number(py));
  out.set("engine",Json::string(e));out.set("evidence",reader->call_evidence());reader->close();
  need(rows.size()>1,"数据表没有有效记录");
  string data="[";
  for(const auto &r:rows){if(data.size()>1)data+=',';data+=rowJson(r);}
  data+="]";
  out.set("digest",Json::string(sha256_hex(data)));
  out.set("n",Json::integer(rows.size()-1));
  out.set("ok",Json::boolean(true));
  if(string(av[5])=="apply"){
   out.set("profile",summary(rows));
   need(write_file_text("rows.json",data),"未能写入记录");
  }
 }catch(const exception &e){out.set("ok",Json::boolean(false));out.set("error",Json::string(e.what()));}
 if(child)CloseHandle(child);
 return write_file_text("result.json",out.dump())?0:1;
}
