import {requestJson} from './http'
export const fetchProjects=()=>requestJson('/projects/')
