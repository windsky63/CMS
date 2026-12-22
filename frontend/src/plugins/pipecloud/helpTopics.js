import catalog from './helpCatalog.json' with {type:'json'}
export default catalog.map(topic => ({
  ...topic,
  id: `pipecloud.${topic.id}`,
  route: topic.id === 'settings' ? '/settings' : `/pipecloud${topic.route}`,
}))
