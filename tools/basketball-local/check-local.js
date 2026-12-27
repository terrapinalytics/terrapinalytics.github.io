const data=JSON.parse(require('fs').readFileSync(process.argv[2],'utf8')),fs=require('fs'),ratingPools={};
eval(fs.readFileSync(__dirname+'/query.js','utf8'));
let n=0;
for(const type of ['five','blue','top50','top100','200','all']){
 eval(fs.readFileSync('assets/cbb-recruiting/class-'+type+'.js','utf8'));
 for(const [year,c] of Object.entries(ratingPools[type]))Object.keys(data.schools).forEach((school,i)=>{
  [50,100,150,250,500].forEach((radius,j)=>{
    const list=localPlayers({school,year,type,radius});
    const counts=[list.length,list.filter(x=>x[1]).length,list.filter(x=>x[1]===school).length]
    if(counts.join()!=c.stats[i][2+j].join())throw Error([school,year,type,radius]);
    if(school==='Maryland'&&year==2026&&type==='200'&&radius===50)console.log(counts)
    n++;
  })
 })
}
console.log(n)
