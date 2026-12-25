from dataclasses import dataclass, field
from importlib import import_module
from pkgutil import iter_modules
from functools import lru_cache
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import json
import re
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

API_VERSION = 1
_validation_plugins = ContextVar('form_validation_plugins', default=None)

@dataclass(frozen=True)
class Plugin:
    id: str
    version: str = '1.0.0'
    api_version: int = API_VERSION
    requires: tuple = ()
    permissions: dict = field(default_factory=dict)
    urls: str = ''
    setup: str = ''
    permission_rules: tuple = ()
    dependency_versions: dict = field(default_factory=dict)
    description: str = ''
    django_app: str = ''
    field_controls: dict = field(default_factory=dict)
    config_version: int = 1
    config_defaults: dict = field(default_factory=dict)
    config_validator: str = ''
    config_upgrades: dict = field(default_factory=dict)
    default_application: dict = field(default_factory=dict)
    singleton_application: bool = False
    application_extension: dict = field(default_factory=dict)
    application_permissions: tuple = ()
    application_initializer: str = ''
    application_init_version: int = 1
    record_hooks: tuple = ()
    private_forms: str = ''
    form_design_policy: str = ''
    job_handlers: dict = field(default_factory=dict)
    data_pack: str = ''
    ai_tools: dict = field(default_factory=dict)
    menu_node_handlers: dict = field(default_factory=dict)
    dashboard_panels: dict = field(default_factory=dict)


def version_tuple(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d+\.\d+\.\d+', value):
        raise ImproperlyConfigured(f'Invalid semantic version: {value}')
    return tuple(int(n) for n in value.split('.'))


def satisfies(version, spec):
    current = version_tuple(version)
    for clause in spec.split(','):
        match = re.fullmatch(r'\s*(>=|<=|==|>|<)\s*(\d+\.\d+\.\d+)\s*', clause)
        if not match: raise ImproperlyConfigured(f'Invalid dependency range: {spec}')
        expected = version_tuple(match[2])
        if not {'>=':current>=expected,'<=':current<=expected,'==':current==expected,'>':current>expected,'<':current<expected}[match[1]]: return False
    return True


def validate(plugins):
    from .permissions import BASE_PERMISSIONS
    result, visiting, ordered = {}, set(), []
    for plugin in plugins:
        if not isinstance(plugin, Plugin): raise ImproperlyConfigured('Manifest must export a Plugin contract')
        if not isinstance(plugin.menu_node_handlers, dict): raise ImproperlyConfigured('Invalid menu node handlers')
        for kind, spec in plugin.menu_node_handlers.items():
            if kind != plugin.id or kind in {'form','group'} or not isinstance(spec,dict) or set(spec) != {'permission','delete'}:
                raise ImproperlyConfigured('Menu node handlers must belong to their plugin')
            if not isinstance(spec['delete'],str) or not spec['delete'].startswith(f'plugins.{plugin.id}.') or not isinstance(spec['permission'],str) or spec['permission'] not in plugin.permissions:
                raise ImproperlyConfigured('Invalid menu node permission or callback')
        if not isinstance(plugin.dashboard_panels,dict):raise ImproperlyConfigured('Invalid dashboard panels')
        for key,callback in plugin.dashboard_panels.items():
            if not key.startswith(plugin.id+'.') or not isinstance(callback,str) or not callback.startswith('plugins.'+plugin.id+'.'):
                raise ImproperlyConfigured('Dashboard panels must belong to their plugin')
        if not isinstance(plugin.ai_tools,dict):raise ImproperlyConfigured('AI tools must be an object')
        for name,spec in plugin.ai_tools.items():
            if not isinstance(name,str) or not re.fullmatch(re.escape(plugin.id)+r'_[a-z][a-z0-9_]{0,45}',name) or not isinstance(spec,dict) or set(spec)-{'description','parameters','mode','authorize','handler','prepare'}:raise ImproperlyConfigured('Invalid AI tool contract')
            if spec.get('mode') not in {'read','write'} or not isinstance(spec.get('description'),str) or not 1<=len(spec['description'])<=1000 or not isinstance(spec.get('parameters'),dict):raise ImproperlyConfigured('Invalid AI tool metadata')
            for key in ['authorize','handler']+(['prepare'] if spec['mode']=='write' else []):
                if not isinstance(spec.get(key),str) or not spec[key].startswith(f'plugins.{plugin.id}.'):raise ImproperlyConfigured('AI callbacks must belong to their plugin')
        if not isinstance(plugin.data_pack,str) or plugin.data_pack and (not re.fullmatch(r'v[1-9][0-9]*\.json',plugin.data_pack) or not (plugin.default_application or plugin.application_extension)):raise ImproperlyConfigured('Data packs require an application and versioned JSON filename')
        if not isinstance(plugin.job_handlers, dict): raise ImproperlyConfigured(f'Invalid job handlers: {plugin.id}')
        for key, spec in plugin.job_handlers.items():
            if not isinstance(key, str) or key.startswith('platform.') or len(key)>120 or not re.fullmatch(re.escape(plugin.id)+r'\.[a-z][a-z0-9_]*',key) or not isinstance(spec, dict):
                raise ImproperlyConfigured(f'Invalid job handler: {key}')
            if set(spec)-{'handler','authorize','title','timeout','attempts'} or any(not isinstance(spec.get(name), str) or not spec[name].startswith(f'plugins.{plugin.id}.') for name in ('handler','authorize')):
                raise ImproperlyConfigured(f'Invalid job callbacks: {key}')
            if not isinstance(spec.get('title'), str) or not 1 <= len(spec['title']) <= 120 or type(spec.get('timeout',600)) is not int or not 1 <= spec.get('timeout',600) <= 3600 or type(spec.get('attempts',3)) is not int or not 1 <= spec.get('attempts',3) <= 5:
                raise ImproperlyConfigured(f'Invalid job limits: {key}')
        if not isinstance(plugin.record_hooks,(tuple,list)) or any(not isinstance(hook,str) or not hook.startswith(f'plugins.{plugin.id}.') for hook in plugin.record_hooks):
            raise ImproperlyConfigured(f'Invalid record hooks: {plugin.id}')
        if not isinstance(plugin.form_design_policy,str) or plugin.form_design_policy and not plugin.form_design_policy.startswith(f'plugins.{plugin.id}.'):
            raise ImproperlyConfigured(f'Invalid form design policy: {plugin.id}')
        if not isinstance(plugin.private_forms, str) or plugin.private_forms and not plugin.private_forms.startswith(f'plugins.{plugin.id}.'):
            raise ImproperlyConfigured(f'Invalid private form provider: {plugin.id}')
        if not isinstance(plugin.default_application, dict):
            raise ImproperlyConfigured(f'Invalid default application: {plugin.id}')
        if type(plugin.singleton_application) is not bool or plugin.singleton_application and not plugin.default_application:
            raise ImproperlyConfigured(f'Invalid singleton application: {plugin.id}')
        if type(plugin.application_init_version) is not int or plugin.application_init_version < 1:
            raise ImproperlyConfigured(f'Invalid application initialization version: {plugin.id}')
        if plugin.application_initializer and (not (plugin.default_application or plugin.application_extension) or not plugin.application_initializer.startswith(f'plugins.{plugin.id}.')):
            raise ImproperlyConfigured(f'Invalid application initializer: {plugin.id}')
        if plugin.default_application:
            app = plugin.default_application
            if not isinstance(app, dict) or set(app) != {'name', 'entry'} or not isinstance(app['name'], str) or not 1 <= len(app['name'].strip()) <= 120 or not isinstance(app['entry'], str) or not re.fullmatch(r'/' + re.escape(plugin.id) + r'(?:/[a-z0-9_/-]*)?', app['entry']):
                raise ImproperlyConfigured(f'Invalid default application: {plugin.id}')
        if not isinstance(plugin.application_extension, dict) or plugin.application_extension and plugin.default_application:
            raise ImproperlyConfigured(f'Invalid application extension: {plugin.id}')
        if plugin.application_extension:
            extension = plugin.application_extension
            if (set(extension) != {'name', 'entry', 'permission'} or not isinstance(extension['name'], str)
                    or not 1 <= len(extension['name'].strip()) <= 120 or not isinstance(extension['entry'], str)
                    or not re.fullmatch(r'/' + re.escape(plugin.id) + r'(?:/[a-z0-9_/-]*)?', extension['entry'])
                    or extension['permission'] not in plugin.permissions):
                raise ImproperlyConfigured(f'Invalid application extension: {plugin.id}')
        if not isinstance(plugin.requires,(tuple,list)) or any(not isinstance(key,str) for key in plugin.requires) or len(set(plugin.requires)) != len(plugin.requires):
            raise ImproperlyConfigured(f'Invalid dependencies: {plugin.id}')
        if not isinstance(plugin.permissions,dict) or not isinstance(plugin.field_controls,dict) or not isinstance(plugin.config_upgrades,dict):
            raise ImproperlyConfigured(f'Invalid plugin metadata: {plugin.id}')
        if not re.fullmatch(r'[a-z][a-z0-9_]{0,39}', plugin.id): raise ImproperlyConfigured(f'Invalid plugin id: {plugin.id}')
        if (not isinstance(plugin.application_permissions, tuple)
                or plugin.application_permissions and not (plugin.default_application or plugin.application_extension)
                or any(not isinstance(code, str) or code not in BASE_PERMISSIONS and code not in plugin.permissions
                       for code in plugin.application_permissions)):
            raise ImproperlyConfigured(f'Invalid application permissions: {plugin.id}')
        version_tuple(plugin.version)
        if type(plugin.config_version) is not int or plugin.config_version < 1 or not isinstance(plugin.config_defaults, dict):
            raise ImproperlyConfigured(f'Invalid plugin configuration: {plugin.id}')
        for hook in [plugin.config_validator, *plugin.config_upgrades.values()]:
            if hook and not hook.startswith(f'plugins.{plugin.id}.'): raise ImproperlyConfigured(f'Invalid configuration hook: {plugin.id}')
        for key, control in plugin.field_controls.items():
            from .field_types import TYPES
            if not key.startswith(plugin.id + '.') or control.get('base_type') not in TYPES:
                raise ImproperlyConfigured(f'Invalid field control: {key}')
            validator = control.get('validator', '')
            if validator and not validator.startswith(f'plugins.{plugin.id}.'): raise ImproperlyConfigured(f'Invalid field validator: {key}')
            options_validator=control.get('options_validator','')
            if options_validator and not options_validator.startswith(f'plugins.{plugin.id}.'):raise ImproperlyConfigured(f'Invalid field options validator: {key}')
            field_validator=control.get('field_validator','')
            if field_validator and not field_validator.startswith(f'plugins.{plugin.id}.'):raise ImproperlyConfigured(f'Invalid field value validator: {key}')
        if plugin.id in result: raise ImproperlyConfigured(f'Duplicate plugin: {plugin.id}')
        if type(plugin.api_version) is not int or plugin.api_version != API_VERSION: raise ImproperlyConfigured(f'Incompatible plugin: {plugin.id}')
        result[plugin.id] = plugin
    for plugin in plugins:
        for dependency, spec in plugin.dependency_versions.items():
            if dependency not in plugin.requires: raise ImproperlyConfigured(f'Undeclared dependency: {dependency}')
            if dependency in result and not satisfies(result[dependency].version, spec):
                raise ImproperlyConfigured(f'Dependency version mismatch: {plugin.id} requires {dependency} {spec}')
    def visit(key):
        if key in visiting: raise ImproperlyConfigured(f'Plugin dependency cycle: {key}')
        if key not in result: raise ImproperlyConfigured(f'Missing plugin dependency: {key}')
        if result[key] in ordered: return
        visiting.add(key)
        for dependency in result[key].requires: visit(dependency)
        visiting.remove(key); ordered.append(result[key])
    for key in result: visit(key)
    permissions = set()
    rules = set()
    for plugin in ordered:
        for code in plugin.permissions:
            if code in permissions or code in BASE_PERMISSIONS: raise ImproperlyConfigured(f'Duplicate permission: {code}')
            permissions.add(code)
        for prefix, methods, code in plugin.permission_rules:
            if not prefix or not methods or code not in permissions | BASE_PERMISSIONS.keys() | {c for p in ordered for c in p.permissions}:
                raise ImproperlyConfigured(f'Invalid permission rule: {plugin.id}')
            for method in methods:
                if method not in ('GET','HEAD','OPTIONS','POST','PUT','PATCH','DELETE') or (prefix,method) in rules:
                    raise ImproperlyConfigured(f'Duplicate or invalid endpoint rule: {prefix} {method}')
                rules.add((prefix,method))
    return tuple(ordered)


def discover():
    import plugins
    discovered = {}
    for entry in iter_modules(plugins.__path__):
        if entry.ispkg:
            module = f'plugins.{entry.name}.manifest'
            try: manifest = import_module(module)
            except ModuleNotFoundError as exc:
                if exc.name == module: continue
                raise
            if manifest.plugin.id != entry.name: raise ImproperlyConfigured(f'Plugin directory must match id: {entry.name}')
            if manifest.plugin.id in discovered: raise ImproperlyConfigured(f'Duplicate plugin id: {manifest.plugin.id}')
            discovered[manifest.plugin.id] = manifest.plugin
    return discovered


def configured_ids():
    explicit = getattr(settings, 'ERP_ENABLED_PLUGINS', None)
    if explicit is not None: return explicit
    state = Path(getattr(settings, 'ERP_PLUGIN_STATE_FILE', settings.BASE_DIR / '.plugin-state.json'))
    if state.exists():
        try: return json.loads(state.read_text(encoding='utf-8'))['enabled']
        except (ValueError, KeyError, TypeError) as exc: raise ImproperlyConfigured('Invalid plugin state file') from exc
    return tuple(sorted(discover()))


def model_apps():
    """Keep schema applications installed even when their feature routes are disabled."""
    return [p.django_app for p in discover().values() if p.django_app]


@lru_cache(maxsize=1)
def installed():
    discovered = discover()
    enabled = configured_ids()
    if not isinstance(enabled, (tuple, list)) or any(not isinstance(key, str) for key in enabled) or len(set(enabled)) != len(enabled):
        raise ImproperlyConfigured('Plugin list must contain unique identifiers')
    unknown = set(enabled) - discovered.keys()
    if unknown: raise ImproperlyConfigured(f'Unknown plugins: {unknown}')
    return validate([discovered[key] for key in enabled])


def setup():
    for plugin in installed():
        if plugin.setup:
            module, name = plugin.setup.rsplit('.', 1)
            getattr(import_module(module), name)()


def urls():
    from django.urls import include, path
    return [path('', include(plugin.urls)) for plugin in installed() if plugin.urls]


def endpoint_permission(suffix, method):
    matches = [(prefix, code) for plugin in installed() for prefix, methods, code in plugin.permission_rules
               if suffix.startswith(prefix) and method in methods]
    if not matches: return None
    return max(matches, key=lambda item: len(item[0]))[1]


def field_control(key):
    plugins = _validation_plugins.get()
    return next((p.field_controls[key] for p in (installed() if plugins is None else plugins) if key in p.field_controls), None)


def menu_node_handler(kind):
    return next((plugin.menu_node_handlers[kind] for plugin in installed() if kind in plugin.menu_node_handlers), None)


def validation_registry():
    plugins=_validation_plugins.get()
    return installed() if plugins is None else plugins


@contextmanager
def validation_plugins(plugins):
    """Validate deployment initialization without changing live route/permission registration."""
    token = _validation_plugins.set(plugins)
    try: yield
    finally: _validation_plugins.reset(token)
