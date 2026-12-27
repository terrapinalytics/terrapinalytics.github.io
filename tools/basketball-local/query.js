function localPlayers({school,year,radius,type}){
  const cut={five:Infinity,blue:Infinity,top50:50,top100:100,200:200,all:Infinity};
  if(!Object.hasOwn(cut,type)||!Object.hasOwn(data.schools,school)||!Object.hasOwn(data.years,year)||![50,100,150,250,500].includes(+radius))return null;
  const [x,y]=data.schools[school],rad=Math.PI/180;
  const list=[];
  for(const [order,stars,name,team,lat,lon] of data.years[year]){
    if(order>cut[type]||stars<(type==='five'?5:type==='blue'?4:0))continue;
    const v=Math.sin((lat-x)*rad/2)**2+Math.cos(lat*rad)*Math.cos(x*rad)*Math.sin((lon-y)*rad/2)**2;
    const mi=7917.5226*Math.asin(Math.sqrt(Math.min(1,v)));
    if(mi<=radius)list.push([name,team,Math.round(mi)]);
  }
  return list;
}
