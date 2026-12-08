# Modelo de datos — Sentinel CMMS (Minerva)

Documento para generar un diagrama entidad-relación (ERD) del sistema.

> **Stack**: Django 5 + PostgreSQL. Todas las PKs son `UUID`. Multi-tenant jerárquico: `Company → Division → Area → Equipment`. Modelo de usuario personalizado: `accounts.User` (hereda de `AbstractUser`).

---

## 1. Formato recomendado para el diagrama

El formato **universal y abrible desde editores conocidos** que recomiendo es **[Mermaid](https://mermaid.js.org/)** con sintaxis `erDiagram`:

- Es **texto plano** → versionable en git.
- Se renderiza de forma nativa en **GitHub, GitLab, VS Code** (con la extensión "Markdown Preview Mermaid Support" o "Mermaid Preview"), **Obsidian**, **Notion**, **Typora**, etc.
- Claude Web puede generarlo directamente en la conversación y se visualiza en el momento.
- Si se desea un formato más "visual/editable", se puede exportar desde Mermaid a SVG/PNG, o bien pasarlo a **dbdiagram.io** (sintaxis DBML) o **draw.io** (`.drawio` / XML).

**Alternativas equivalentes:**
| Formato | Editor | Ventaja |
|---|---|---|
| Mermaid `erDiagram` | VS Code, GitHub, Obsidian | Texto plano, versionable |
| DBML (dbdiagram.io) | dbdiagram.io web | Visual interactivo |
| PlantUML | VS Code + plugin | Muy potente |
| draw.io (`.drawio`) | draw.io / VS Code ext. | Edición manual libre |

Sugerencia: **pedir a Claude Web el diagrama en Mermaid y además en DBML**, para cubrir ambos casos de uso.

---

## 2. Instrucciones para Claude Web

> Pega este documento completo en Claude Web y pídele:
>
> *"A partir del modelo de datos de abajo, genera un diagrama entidad-relación completo en sintaxis **Mermaid `erDiagram`**. Incluye todas las entidades, sus campos principales (PK, FKs y atributos relevantes), y las cardinalidades correctas (1-a-muchos, muchos-a-muchos). Luego, genera la misma representación en sintaxis **DBML** para dbdiagram.io. Agrupa visualmente las entidades por módulo (accounts, core, assets, maintenance, inventory, lubrication, predictive, shutdowns, sap_connector, sync)."*

---

## 3. Convenciones

- **PK**: toda tabla tiene `id : UUID` (no se repite abajo por brevedad).
- **Timestamps**: muchas tablas tienen `created_at` / `updated_at`; se omiten cuando no son relevantes para el ERD.
- **Borrado**: cada FK indica su comportamiento (`CASCADE`, `SET_NULL`, `PROTECT`).
- **M2M**: "many-to-many" explícito, con tabla intermedia cuando existe.
- **Multi-tenant**: casi todas las tablas operativas cuelgan de `core.Company`.

---

## 4. Módulo `accounts` — Usuarios, roles y turnos

### User (`accounts_user`) — hereda de `AbstractUser`
- `username`, `first_name`, `last_name`, `email`, `password` (Django)
- `employee_code` (str 20)
- `phone` (str 20, null)
- `role` : enum {PLATFORM_ADMIN, SUPERINTENDENT, SUPERVISOR, TECHNICIAN, PLANNER, VIEWER}
- `is_field_worker` (bool)
- `preferred_language` (str 5)
- `avatar` (image)
- **FK** `company` → `core.Company` (CASCADE, nullable)
- **FK** `division` → `core.Division` (SET_NULL, nullable)
- **M2M** `specialties` → `Specialty`

### Specialty (`accounts_specialty`)
- `name` : enum {MECHANICAL, ELECTRICAL, INSTRUMENTATION, HYDRAULIC, WELDING, CIVIL, GENERAL}
- `description` (text)

### Shift (`accounts_shift`)
- **FK** `division` → `core.Division` (CASCADE)
- `name`, `start_time`, `end_time`, `days_on` (int), `days_off` (int)

### CrewAssignment (`accounts_crew_assignment`)
- **FK** `user` → `User` (CASCADE)
- **FK** `shift` → `Shift` (CASCADE)
- **FK** `supervisor` → `User` (SET_NULL, nullable)
- `start_date`, `end_date`

---

## 5. Módulo `core` — Jerarquía organizacional

### Company (`core_company`)
- `name`, `code` (unique), `industry` (enum), `industry_profile` (enum), `logo`, `timezone`, `language`, `created_at`, `updated_at`

### Division (`core_division`)
- **FK** `company` → `Company` (CASCADE)
- `name`, `code`, `location_description`, `latitude`, `longitude`, `is_active`
- **unique**: (`company`, `code`)

### Area (`core_area`)
- **FK** `division` → `Division` (CASCADE)
- `name`, `code`, `description`, `map_svg`, `map_origin_x`, `map_origin_y`
- **unique**: (`division`, `code`)

### AuditLog (`core_audit_log`)
- **FK** `company` → `Company` (CASCADE, nullable)
- **FK** `user` → `User` (SET_NULL, nullable)
- `action` : enum {CREATE, UPDATE, DELETE}
- `entity_type`, `entity_id`, `entity_label`, `changes` (JSON), `ip_address`, `created_at`

### Alert (`core_alert`)
- **FK** `company` → `Company` (CASCADE)
- **FK** `equipment` → `assets.Equipment` (SET_NULL, nullable)
- **FK** `resolved_by` → `User` (SET_NULL, nullable)
- `category`, `severity`, `title`, `message`, `source_type`, `source_id`, `is_read`, `is_resolved`, `resolved_at`, `created_at`

---

## 6. Módulo `assets` — Equipos y componentes

### SystemCategory (`assets_system_category`)
- **FK** `company` → `core.Company` (CASCADE)
- `name`, `code`; **unique**: (`company`, `code`)

### Equipment (`assets_equipment`)
- **FK** `area` → `core.Area` (CASCADE)
- **FK** `system_category` → `SystemCategory` (SET_NULL, nullable)
- `name`, `code` (unique), `serial_number`, `brand`, `model`, `manufacturer`, `description`, `photo`, `year_manufactured`, `year_installed`
- `criticality` : enum {A_CRITICAL, B_IMPORTANT, C_GENERAL}
- `status` : enum {OPERATIONAL, DEGRADED, OUT_OF_SERVICE, DECOMMISSIONED}
- `rated_power`, `rated_capacity`, `operating_conditions`, `qr_code` (unique), `map_position_x`, `map_position_y`, `is_active`

### Component (`assets_component`)
- **FK** `equipment` → `Equipment` (CASCADE)
- `name`, `code`, `part_number`, `description`, `is_replaceable`
- **unique**: (`equipment`, `code`)

### EquipmentMeter (`assets_equipment_meter`)
- **FK** `equipment` → `Equipment` (CASCADE)
- `name`, `unit`, `current_reading`, `last_reading_date`

### MeterReading (`assets_meter_reading`)
- **FK** `meter` → `EquipmentMeter` (CASCADE)
- **FK** `recorded_by` → `User` (SET_NULL)
- `value`, `reading_date`, `source` (MANUAL/AUTOMATIC/SYNC), `notes`

### EquipmentDocument (`assets_equipment_document`)
- **FK** `equipment` → `Equipment` (CASCADE)
- **FK** `uploaded_by` → `User` (SET_NULL)
- `title`, `document_type`, `file`, `uploaded_at`

---

## 7. Módulo `maintenance` — Planes y órdenes de trabajo

### FailureCode / CauseCode / RemedyCode
- **FK** `company` → `core.Company` (CASCADE)
- `code`, `description`; **unique**: (`company`, `code`)
- FailureCode añade `category` (enum)

### MaintenancePlan (`maintenance_plan`)
- **FK** `company` → `core.Company` (CASCADE)
- **FK** `created_by` → `User` (SET_NULL)
- `name`, `code` (unique), `description`, `maintenance_type` (enum), `is_active`

### MaintenancePlanEquipment (`maintenance_plan_equipment`) — tabla M2M
- **FK** `plan` → `MaintenancePlan` (CASCADE)
- **FK** `equipment` → `assets.Equipment` (CASCADE)
- **unique**: (`plan`, `equipment`)

### MaintenanceTrigger (`maintenance_trigger`)
- **FK** `plan` → `MaintenancePlan` (CASCADE)
- `trigger_type` (CALENDAR/METER/CONDITION), `interval_days`, `cron_expression`, `meter_type`, `meter_interval`, `condition_parameter`, `condition_operator`, `condition_threshold`, `tolerance_before`, `tolerance_after`, `last_triggered`, `next_due`

### MaintenanceProcedure (`maintenance_procedure`)
- **FK** `plan` → `MaintenancePlan` (CASCADE)
- **M2M** `required_specialties` → `accounts.Specialty`
- `name`, `estimated_duration_minutes`, `required_personnel_count`, `safety_permits` (JSON), `required_ppe` (JSON), `required_tools`, `version`

### ChecklistTemplate (`maintenance_checklist_template`)
- **FK** `procedure` → `MaintenanceProcedure` (CASCADE)
- **FK** `depends_on` → `ChecklistTemplate` self (SET_NULL)
- `order`, `description`, `step_type` (CHECK/MEASUREMENT/PHOTO/TEXT/SELECTION/TORQUE), `min_value`, `max_value`, `unit`, `options` (JSON), `is_required`, `safety_note`, `reference_photo`, `can_generate_work_order`, `wo_generation_condition`, `wo_template_title`, `wo_template_priority`, `wo_template_type`, `estimated_duration_minutes`, `group_name`

### WorkOrder (`maintenance_work_order`)
- `number` (unique), `title`, `description`, `maintenance_type`, `priority`, `status` (máquina de estados con `VALID_TRANSITIONS`)
- **FK** `company` → `core.Company` (CASCADE)
- **FK** `division` → `core.Division` (CASCADE)
- **FK** `equipment` → `assets.Equipment` (CASCADE)
- **FK** `component` → `assets.Component` (SET_NULL, nullable)
- **FK** `plan` → `MaintenancePlan` (SET_NULL, nullable)
- **FK** `procedure` → `MaintenanceProcedure` (SET_NULL, nullable)
- **FK** `assigned_to` → `User` (SET_NULL, nullable)
- **M2M** `assigned_crew` → `User`
- **FK** `closed_by`, `requested_by`, `rescheduled_by` → `User` (SET_NULL)
- **FK** `failure_code`, `cause_code`, `remedy_code` → códigos (SET_NULL)
- **FK** `external_provider` → `shutdowns.ExternalProvider` (SET_NULL)
- `window_start`, `window_ideal`, `window_end`, `started_at`, `completed_at`, `closed_at`, `estimated_hours`, `actual_hours`, `downtime_hours`, `notes`, `created_at`, `updated_at`, `original_window_end`, `reschedule_reason`, `reschedule_count`, `requires_oem`, `external_reference`

### WorkOrderStatusLog (`maintenance_work_order_status_log`)
- **FK** `work_order` → `WorkOrder` (CASCADE)
- **FK** `changed_by` → `User` (SET_NULL)
- `from_status`, `to_status`, `changed_at`, `reason`

### ChecklistResponse (`maintenance_checklist_response`)
- **FK** `work_order` → `WorkOrder` (CASCADE)
- **FK** `template` → `ChecklistTemplate` (CASCADE)
- **FK** `completed_by` → `User` (SET_NULL)
- **FK** `generated_work_order` → `WorkOrder` (SET_NULL, nullable) — WO auto-generada
- `value_check`, `value_numeric`, `value_text`, `value_photo`, `is_within_spec`, `completed_at`, `notes`, `synced`, `started_at`, `duration_minutes`
- **unique**: (`work_order`, `template`)

---

## 8. Módulo `inventory` — Almacenes y repuestos

### Warehouse (`inventory_warehouse`)
- **FK** `division` → `core.Division` (CASCADE)
- `name`, `code`; **unique**: (`division`, `code`)

### SparePart (`inventory_spare_part`)
- **FK** `company` → `core.Company` (CASCADE)
- **M2M** `compatible_equipment` → `assets.Equipment`
- `sku` (unique), `external_id`, `sku_erp`, `part_number`, `name`, `description`, `category`, `unit_of_measure`, `criticality`, `photo`, `unit_cost`, `lead_time_days`

### StockLevel (`inventory_stock_level`)
- **FK** `spare_part` → `SparePart` (CASCADE)
- **FK** `warehouse` → `Warehouse` (CASCADE)
- `quantity_on_hand`, `quantity_reserved`, `min_stock`, `max_stock`, `reorder_point`, `bin_location`
- **unique**: (`spare_part`, `warehouse`)

### StockMovement (`inventory_stock_movement`)
- **FK** `spare_part` → `SparePart` (CASCADE)
- **FK** `warehouse` → `Warehouse` (CASCADE)
- **FK** `work_order` → `maintenance.WorkOrder` (SET_NULL)
- **FK** `performed_by` → `User` (SET_NULL)
- `movement_type`, `quantity`, `reference`, `performed_at`, `notes`

### SparePartUsage (`inventory_spare_part_usage`)
- **FK** `work_order` → `maintenance.WorkOrder` (CASCADE)
- **FK** `spare_part` → `SparePart` (CASCADE)
- `quantity_used`, `unit_cost_at_usage`, `notes`

---

## 9. Módulo `lubrication`

### LubricantCatalog (`lubrication_lubricant_catalog`)
- **FK** `company` → `core.Company` (CASCADE)
- `name`, `brand`, `specification`, `lubricant_type`, `viscosity_grade`, `base_type`, `application`, `operating_temp_min`, `operating_temp_max`, `approved_equivalents` (JSON), `safety_datasheet_url`, `is_active`

### LubricationPoint (`lubrication_point`)
- **FK** `equipment` → `assets.Equipment` (CASCADE)
- **FK** `component` → `assets.Component` (SET_NULL)
- **FK** `lubricant` → `LubricantCatalog` (PROTECT)
- `name`, `code` (unique), `method`, `quantity`, `quantity_unit`, `total_capacity`, `frequency_type`, `frequency_days`, `access_instructions`, `requires_equipment_stopped`, `safety_notes`, `photo`, `map_position_x`, `map_position_y`, `is_active`

### LubricationRoute (`lubrication_route`)
- **FK** `division` → `core.Division` (CASCADE)
- **FK** `assigned_specialty` → `accounts.Specialty` (SET_NULL)
- **M2M** `points` → `LubricationPoint` (through `LubricationRoutePoint`)
- `name`, `code` (unique), `frequency_type`, `estimated_duration_minutes`, `is_active`

### LubricationRoutePoint (`lubrication_route_point`)
- **FK** `route` → `LubricationRoute` (CASCADE)
- **FK** `point` → `LubricationPoint` (CASCADE)
- `order`, `special_instructions`; **unique**: (`route`, `point`)

### LubricationExecution (`lubrication_execution`)
- **FK** `route` → `LubricationRoute` (SET_NULL, nullable)
- **FK** `point` → `LubricationPoint` (CASCADE)
- **FK** `executed_by` → `User` (SET_NULL)
- **FK** `lubricant_used` → `LubricantCatalog` (PROTECT)
- `executed_at`, `quantity_applied`, `status`, `skip_reason`, `observations`, `photo`, `synced`

### OilAnalysisSample (`lubrication_oil_analysis_sample`)
- **FK** `lubrication_point` → `LubricationPoint` (CASCADE)
- **FK** `work_order` → `maintenance.WorkOrder` (SET_NULL, nullable)
- **FK** `sampled_by`, `closed_by` → `User` (SET_NULL)
- `sample_number` (unique), `sampled_at`, `sent_to_lab`, `sent_at`, `oil_hours`, `equipment_hours`, `status`, `results_received_at`
- Resultados: `viscosity_40`, `viscosity_100`, `tan_value`, `tbn_value`, `water_content_pct`, `iso_cleanliness`, `fe_ppm`, `cu_ppm`, `cr_ppm`, `al_ppm`, `si_ppm`, `pb_ppm`, `sn_ppm`, `ferrography_notes`, `lab_report_file`
- `overall_condition`, `recommended_action`, `action_taken`, `closed_at`

### OilAnalysisThreshold (`lubrication_oil_analysis_threshold`)
- **FK** `lubricant` → `LubricantCatalog` (CASCADE)
- `parameter`, `warning_min`, `warning_max`, `critical_min`, `critical_max`, `unit`
- **unique**: (`lubricant`, `parameter`)

---

## 10. Módulo `predictive`

### PredictiveTechnique (`predictive_technique`)
- **FK** `company` → `core.Company` (CASCADE)
- `name`, `code`, `description`, `standard_reference`, `required_equipment`, `required_certification`
- **unique**: (`company`, `code`)

### MeasurementPoint (`predictive_measurement_point`)
- **FK** `equipment` → `assets.Equipment` (CASCADE)
- **FK** `component` → `assets.Component` (SET_NULL)
- **FK** `technique` → `PredictiveTechnique` (CASCADE)
- `name`, `code` (unique), `location_description`, `parameter`, `unit`, `direction`, `normal_min`, `normal_max`, `warning_value`, `critical_value`, `alarm_type`, `measurement_frequency_days`, `photo`, `is_active`

### PredictiveRoute (`predictive_route`)
- **FK** `division` → `core.Division` (CASCADE)
- **FK** `technique` → `PredictiveTechnique` (CASCADE)
- **FK** `assigned_to` → `User` (SET_NULL)
- **M2M** `points` → `MeasurementPoint` (through `PredictiveRoutePoint`)
- `name`, `code` (unique), `frequency_days`, `estimated_duration_minutes`, `is_active`

### PredictiveRoutePoint (`predictive_route_point`)
- **FK** `route` → `PredictiveRoute` (CASCADE)
- **FK** `point` → `MeasurementPoint` (CASCADE)
- `order`; **unique**: (`route`, `point`)

### PredictiveRouteExecution (`predictive_route_execution`)
- **FK** `route` → `PredictiveRoute` (CASCADE)
- **FK** `executed_by` → `User` (SET_NULL)
- `started_at`, `completed_at`, `status`, `points_measured`, `points_total`, `observations`

### PredictiveReading (`predictive_reading`)
- **FK** `point` → `MeasurementPoint` (CASCADE)
- **FK** `route_execution` → `PredictiveRouteExecution` (SET_NULL, nullable)
- **FK** `recorded_by` → `User` (SET_NULL)
- **FK** `generated_work_order` → `maintenance.WorkOrder` (SET_NULL)
- `value`, `secondary_value`, `reading_date`, `condition`, `spectrum_file`, `thermogram_file`, `notes`, `synced`

### ScadaAlarmConfig (`predictive_scada_alarm`)
- **FK** `equipment` → `assets.Equipment` (CASCADE)
- `parameter`, `description`, `alarm_value`, `trip_value`, `alarm_type`, `unit`, `source_system`, `is_active`

---

## 11. Módulo `shutdowns` — Paradas programadas

### ExternalProvider (`shutdowns_external_provider`)
- **FK** `company` → `core.Company` (CASCADE)
- `name`, `contact_name`, `contact_email`, `contact_phone`, `specialty`, `contract_reference`, `is_active`

### PlannedShutdown (`shutdowns_planned_shutdown`)
- **FK** `company` → `core.Company` (CASCADE)
- **FK** `division` → `core.Division` (CASCADE)
- **FK** `coordinator`, `approved_by` → `User` (SET_NULL)
- **M2M** `equipment` → `assets.Equipment`
- `name`, `code` (unique), `shutdown_type`, `status`, `planned_start`, `planned_end`, `actual_start`, `actual_end`, `planning_deadline`, `notification_date`, `estimated_man_hours`, `actual_man_hours`, `estimated_cost`, `actual_cost`, `external_resources` (JSON), `special_permits` (JSON), `scope_document`, `final_report`, `notes`, `created_at`, `updated_at`

### ShutdownPhase (`shutdowns_phase`)
- **FK** `shutdown` → `PlannedShutdown` (CASCADE)
- `name`, `order`, `planned_start`, `planned_end`, `actual_start`, `actual_end`, `status`

### ShutdownWorkOrder (`shutdowns_work_order`)
- **FK** `shutdown` → `PlannedShutdown` (CASCADE)
- **FK** `phase` → `ShutdownPhase` (CASCADE)
- **FK** `work_order` → `maintenance.WorkOrder` (CASCADE)
- **M2M self** `depends_on` → `ShutdownWorkOrder` (asimétrica — para ruta crítica)
- `sequence`, `is_critical_path`, `notes`

### ShutdownResource (`shutdowns_resource`)
- **FK** `shutdown` → `PlannedShutdown` (CASCADE)
- **FK** `provider` → `ExternalProvider` (SET_NULL, nullable)
- `resource_type`, `description`, `quantity`, `required_from`, `required_until`, `confirmed`, `cost_estimate`, `notes`

---

## 12. Módulo `sap_connector` — Integración con SAP

### SapConfiguration (`sap_configuration`)
- **OneToOne** `company` → `core.Company` (CASCADE)
- `base_url`, `auth_type` (BASIC/OAUTH2), `username`, `password_encrypted` (Fernet), `client_id`, `client_secret_encrypted`, `sap_client`, `enabled`, `dry_run`, `last_test_at`, `last_test_status`

### SapEntityMapping (`sap_entity_mapping`)
- **FK** `company` → `core.Company` (CASCADE)
- `sentinel_entity_type` (EQUIPMENT/WORK_ORDER/MATERIAL), `sentinel_id` (UUID), `sap_id`, `sap_entity_type`, `last_synced_at`, `data_hash`
- **unique**: (`company`, `sentinel_entity_type`, `sentinel_id`)

### SapSyncRun (`sap_sync_run`)
- **FK** `company` → `core.Company` (CASCADE)
- **FK** `triggered_by` → `User` (SET_NULL)
- `started_at`, `finished_at`, `entity_type`, `direction` (PULL/PUSH), `items_processed/created/updated/failed`, `status`, `error_summary`

### SapSyncError (`sap_sync_error`)
- **FK** `run` → `SapSyncRun` (CASCADE)
- `item_external_id`, `item_payload` (JSON), `error_code`, `error_message`, `retry_count`

---

## 13. Módulo `sync` — Cola offline y asistente IA

### SyncQueue (`sync_queue`)
- **FK** `user` → `User` (CASCADE)
- `entity_type`, `entity_id` (UUID), `action`, `payload` (JSON), `created_at`, `synced_at`, `sync_status` (PENDING/SYNCED/CONFLICT/FAILED), `conflict_resolution` (JSON), `retry_count`

### SyncSnapshot (`sync_snapshot`)
- **FK** `user` → `User` (CASCADE)
- `snapshot_type`, `downloaded_at`, `data_hash`, `record_count`

### AIFeedbackLog (`sync_ai_feedback_log`)
- **FK** `user` → `User` (CASCADE)
- **FK** `company` → `core.Company` (CASCADE, nullable)
- `original_text`, `assistant_response`, `correction`, `source`, `locale`, `metadata` (JSON), `created_at`

---

## 14. Resumen de relaciones clave (cardinalidades)

```
Company 1───N Division 1───N Area 1───N Equipment 1───N Component
Company 1───N User
Company 1───N SparePart, MaintenancePlan, LubricantCatalog, ExternalProvider…
Division 1───N Warehouse, Shift, LubricationRoute, PredictiveRoute, Shutdown
Equipment 1───N WorkOrder, LubricationPoint, MeasurementPoint, EquipmentMeter, Component
Equipment N───M SparePart (compatible_spare_parts)
Equipment N───M PlannedShutdown
MaintenancePlan 1───N MaintenanceProcedure 1───N ChecklistTemplate
MaintenancePlan N───M Equipment (tabla MaintenancePlanEquipment)
WorkOrder 1───N ChecklistResponse, StockMovement, SparePartUsage, StatusLog
WorkOrder N───M User (assigned_crew)
User 1───N SyncQueue, AuditLog, MeterReading, etc.
LubricationPoint 1───N OilAnalysisSample
PlannedShutdown 1───N Phase 1───N ShutdownWorkOrder N───1 WorkOrder
```

---

## 15. Notas para el diagrama

1. **Pivot del sistema** = `Equipment`: es la entidad con más relaciones entrantes. Conviene colocarla en el centro.
2. **User** también es altamente conectada (FK desde muchas tablas de auditoría/ejecución). Recomiendo ubicarla en una zona lateral para evitar sobrecargar el centro.
3. **Módulos aislados** (SAP, Sync, AuditLog) pueden dibujarse como clústeres separados.
4. La máquina de estados de `WorkOrder.status` (ver `VALID_TRANSITIONS` en `maintenance/models.py:238`) amerita un **diagrama de estados** aparte si se quiere documentar el flujo operacional.
