"""
Mixins for views and querysets to handle multi-tenancy.
"""
from django.db import models
from rest_framework import serializers


class TenantQuerySetMixin:
    """Mixin to automatically filter querysets by organization."""
    
    def get_queryset(self):
        queryset = super().get_queryset()
        
        # Auto-filter by organization if available
        if (hasattr(self.request, 'organization') and 
            self.request.organization and 
            hasattr(queryset.model, 'organization')):
            queryset = queryset.filter(organization=self.request.organization)
            
        return queryset


class TenantSerializerMixin:
    """Mixin to automatically set organization on create."""
    
    def create(self, validated_data):
        # Auto-set organization if not provided and available
        if (hasattr(self.context['request'], 'organization') and
            self.context['request'].organization and
            'organization' not in validated_data and
            hasattr(self.Meta.model, 'organization')):
            validated_data['organization'] = self.context['request'].organization
            
        return super().create(validated_data)


class SoftDeleteQuerySet(models.QuerySet):
    """QuerySet that supports soft deletion."""
    
    def delete(self):
        return super().update(deleted_at=models.functions.Now())
    
    def hard_delete(self):
        return super().delete()
    
    def alive(self):
        return self.filter(deleted_at__isnull=True)
    
    def dead(self):
        return self.filter(deleted_at__isnull=False)


class SoftDeleteManager(models.Manager):
    """Manager that uses SoftDeleteQuerySet."""
    
    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db)
    
    def alive(self):
        return self.get_queryset().alive()
    
    def dead(self):
        return self.get_queryset().dead()


class SoftDeleteMixin(models.Model):
    """Mixin to add soft delete functionality to models."""
    
    deleted_at = models.DateTimeField(null=True, blank=True)
    
    objects = SoftDeleteManager()
    all_objects = models.Manager()
    
    class Meta:
        abstract = True
    
    def delete(self, using=None, keep_parents=False):
        self.deleted_at = models.functions.Now()
        self.save(using=using)
    
    def hard_delete(self, using=None, keep_parents=False):
        super().delete(using=using, keep_parents=keep_parents)
    
    @property
    def is_deleted(self):
        return self.deleted_at is not None