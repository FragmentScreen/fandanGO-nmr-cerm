import uuid
import time
import json
from datetime import datetime
from dotenv import load_dotenv
from fGOaria import AriaClient, Field, Record, DataManager
from nmrcerm.db.sqlite_db import get_project_value

load_dotenv()

def send_metadata(project_name: str):
    """
    Function that sends FandanGO project info to ARIA with robust error handling

    Args:
        project_name (str): FandanGO project name

    Returns:
        success (bool): if everything went ok or not
        info (dict): bucket, record and field ARIA data
    """

    try:
        visit_id = get_project_value(project_name, 'visit_id')
        metadata_path = get_project_value(project_name, 'metadata_path')
        print(f"visit_id:{visit_id}")
        print(f"metadata_path:{metadata_path}")
        with open(metadata_path, 'r') as file:
            samples = json.load(file)
        aria = AriaClient(True)
        aria.login()
        return upload_visit(aria, int(visit_id), samples)
    except Exception as exc:
        print(f"Critical Error: {exc}")
        return False, str(exc)


def upload_visit(aria, visit_id: int, samples_data: list):
    """Upload samples to an explicit ARIA visit."""
    success = True
    failed_operations = []
    created_records = []
    created_fields = []

    try:
        today = datetime.today()
        visit = aria.new_data_manager(int(visit_id), 'visit', False)
        embargo_date = today.replace(year=today.year + 3, day=28 if (today.month, today.day) == (2, 29) else today.day).strftime('%Y-%m-%d')
        bucket = visit.create_bucket(embargo_date)
        print(f"Bucket ID: {bucket.id}")

        # Create CERM NMR record for project
        sample_record = Record(bucket.id, 'Generic_NMR_CERM', f"CERM NMR Record for Visit {visit_id}")
        visit.push_safe_cli(sample_record)
        print(f"✓ Record created for this sample: {sample_record.id}")

        created_records.append({
            'type': 'CERM NMR record',
            'record_id': sample_record.id
        })

        # Send all metadata under one record
        send_sample_metadata(samples_data, sample_record, visit, created_fields, failed_operations)

        # Summary
        print(f"\n{'='*60}")
        print("UPLOAD SUMMARY")
        print(f"{'='*60}")
        print(f"✓ Records created: {len(created_records)}")
        print(f"✓ Fields created: {len(created_fields)}")
        
        if failed_operations:
            print(f"✗ Failed operations: {len(failed_operations)}")
            for failure in failed_operations:
                print(f"  - {failure}")
        else:
            print("✓ All operations completed successfully!")
            
        info = {
            'bucket': bucket.__dict__,
            'records_created': len(created_records),
            'fields_created': len(created_fields),
            'records_detail': created_records,
            'fields_detail': created_fields,
            'failed_operations': failed_operations
        }

    except Exception as e:
        success = False
        info = str(e)
        print(f"Critical Error: {e}")

    return success, info

def send_sample_metadata(samples_data: dict, record: Record, visit: DataManager,
                         created_fields: list, failed_operations: list):
    print(f"Processing {len(samples_data)} samples...")

    for sample_idx, sample in enumerate(samples_data):
        sample_uuid = str(uuid.uuid4())

        print(f"\n[{sample_idx + 1}/{len(samples_data)}] Processing sample: {sample['name']}")

        try:
            sample_data = {k: v for k, v in sample.items() if k != 'experimentDTO'}

            # Create field for sample data
            sample_field = Field(record.id, 'JSON_NMR_CERM_Sample', sample_data,
                                 description=f"{sample['name']}: {sample_uuid}")

            print(f"  Pushing sample field {sample['name']}: {sample_uuid}...")

            visit.push_safe_cli(sample_field)

            print(f"✓ Sample field created: {getattr(sample_field, 'id', 'unknown')}")

            # Rate limiting
            time.sleep(0.5)

            if not isinstance(sample_field, Field):
                failed_operations.append(f"Sample field creation failed for {sample['name']}")
                continue

            created_fields.append({
                'record_id': record.id,
                'field_id': getattr(sample_field, 'id', 'unknown'),
                'field_type': 'JSON',
                'description': 'Sample data for ' + sample['name'],
                'data': sample_data,
                'field_metadata': sample_field.__dict__ if hasattr(sample_field, '__dict__') else {},
                'field_object': sample_field
            })

            if 'experimentDTO' in sample and sample['experimentDTO']:
                send_dataset_metadata(sample_uuid, sample, record, visit, created_fields, failed_operations)

        except Exception as e:
            failed_operations.append(f"Sample {sample['name']}: {str(e)}")
            print(f"✗ Failed to process sample {sample['name']}: {e}")

def send_dataset_metadata(sample_uuid: str, sample: dict, record: Record, visit: DataManager,
                          created_fields: list, failed_operations: list):
    print(f"  Processing {len(sample['experimentDTO'])} datasets...")

    for dataset_idx, experiment_dto in enumerate(sample['experimentDTO']):
        dataset_id = experiment_dto['id']
        print(f"    [{dataset_idx + 1}] Processing dataset: {dataset_id}")

        try:
            dataset_field = Field(record.id, 'JSON_NMR_CERM_Dataset', experiment_dto,
                                  description=f"Dataset {dataset_id} for Sample {sample_uuid}")

            print(f"      Pushing dataset field {dataset_id} for sample {sample_uuid}")

            visit.push_safe_cli(dataset_field)

            print(f"    ✓ Dataset field created: {getattr(dataset_field, 'id', 'unknown')}")

            time.sleep(0.5)

            if not isinstance(dataset_field, Field):
                failed_operations.append(f"Dataset field creation failed for {dataset_id}")
                continue

            created_fields.append({
                'record_id': record.id,
                'field_id': getattr(dataset_field, 'id', 'unknown'),
                'field_type': 'JSON',
                'description': f"{sample['name']}_Dataset_{dataset_id}",
                'data': experiment_dto,
                'field_metadata': dataset_field.__dict__ if hasattr(dataset_field, '__dict__') else {},
                'field_object': dataset_field
            })

            if 'experimentList' in experiment_dto and experiment_dto['experimentList']:
                send_experiment_metadata(record, visit, experiment_dto, dataset_id, created_fields, failed_operations)

        except Exception as e:
            failed_operations.append(f"Dataset {dataset_id}: {str(e)}")
            print(f"    ✗ Failed to process dataset {dataset_id}: {e}")

def send_experiment_metadata(record: Record, visit: DataManager, experiment_dto: dict, dataset_id: str,
                             created_fields: list, failed_operations: list):
    print(f"      Processing {len(experiment_dto['experimentList'])} experiments...")

    for exp_idx, experiment in enumerate(experiment_dto['experimentList']):
        expno = experiment['expno']
        print(f"        [{exp_idx + 1}] Processing experiment: {expno}")

        try:
            experiment_field = Field(record.id, 'JSON_NMR_CERM_Experiment', experiment,
                                     description=f"Experiment {expno} for dataset {dataset_id}")

            print(f"          Pushing experiment field {expno} for dataset {dataset_id}...")

            visit.push_safe_cli(experiment_field)

            print(f"        ✓ Experiment field created: {getattr(experiment_field, 'id', 'unknown')}")

            time.sleep(0.3)

            if not isinstance(experiment_field, Field):
                failed_operations.append(f"Experiment field creation failed for {expno} in dataset {dataset_id}")
                continue

            created_fields.append({
                'record_id': record.id,
                'field_id': getattr(experiment_field, 'id', 'unknown'),
                'field_type': 'JSON',
                'description': f'Experiment {expno} data',
                'data': experiment,
                'field_metadata': experiment_field.__dict__ if hasattr(experiment_field, '__dict__') else {},
                'field_object': experiment_field
            })

        except Exception as e:
            failed_operations.append(f"Experiment {expno} in dataset {dataset_id}: {str(e)}")
            print(f"        ✗ Failed to process experiment {expno}: {e}")

def perform_action(args):
    success, info = send_metadata(args['name'])
    results = {'success': success, 'info': info}
    return results
