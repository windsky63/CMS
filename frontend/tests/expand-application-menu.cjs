exports.expandApplicationMenu = async function(page) {
  const groups=page.locator('.application-sidebar details')
  for(let index=0;index<await groups.count();index++){
    const group=groups.nth(index)
    if(!await group.evaluate(node=>node.open))await group.locator(':scope > summary').click({position:{x:10,y:18}})
  }
}
